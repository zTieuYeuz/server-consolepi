// Console System agent __VER__
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Runtime.InteropServices;
using System.Drawing;
using System.Security.Cryptography;
using System.Security.AccessControl;
using System.Security.Cryptography.X509Certificates;
using System.Security.Principal;
using Microsoft.Win32;
using System.ServiceProcess;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

public class CsAgent : ServiceBase
{
    const string VER = "__VER__";
    static string Data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "ConsoleSystem");
    static string PsExe = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell\\v1.0\\powershell.exe");
    static JavaScriptSerializer Js = new JavaScriptSerializer { MaxJsonLength = int.MaxValue, RecursionLimit = 64 };
    static volatile bool Halt;
    static string Url = "";
    static X509Certificate2 Client, Ca;
    static readonly object LogLock = new object();
    static readonly Dictionary<string, string> Running = new Dictionary<string, string>();
    static readonly object PfLock = new object();
    static DateTime Started = DateTime.UtcNow;
    static long NdSent = 0;
    static readonly Semaphore PsSlots = new Semaphore(4, 4);
    const string ProductCode = "{6B1F2C9E-4D7A-4E58-9C31-0A5D8E7F4B21}";
    static readonly List<string> Ring = new List<string>();
    static volatile bool PubDirty = true;
    static volatile bool SyncReq;
    static volatile HttpWebRequest CurReq;
    static bool Connected; static long LastOk; static string LastErr = "";
    static List<string> Urls = new List<string>(); static int UrlIdx; static long UrlSwitched;
    static volatile bool DiagRunning;

    public CsAgent() { ServiceName = "ConsoleSystemAgent"; CanStop = true; AutoLog = false; }

    public static void Main(string[] a)
    {
        if (a.Length > 0 && a[0] == "--console") { Init(); Loop(); }
        else if (a.Length > 0 && a[0] == "--tray") RunTray();
        else if (a.Length > 0 && a[0] == "--uninstall") Environment.Exit(DoUninstall(a.Length > 1 ? a[1] : ""));
        else if (a.Length > 0 && a[0] == "--wu-khoi-phuc") Environment.Exit(WuLenhKhoiPhuc());
        else if (a.Length > 0 && a[0] == "--teardown") { Teardown(); Environment.Exit(0); }
        else if (a.Length > 3 && a[0] == "--check-passkey") Environment.Exit(CheckPasskey(a[1], a[2], a[3]));
        else if (a.Length > 2 && a[0] == "--check-local") Environment.Exit(CheckPasskey("", a[1], a[2]));
        else ServiceBase.Run(new CsAgent());
    }

    protected override void OnStart(string[] args)
    {
        Halt = false;
        Bg("wu45", Wu45Loop);   // truoc va doc lap voi viec nap chung chi
        Thread t = new Thread(delegate() {
            // chua lay lai duoc thu muc du lieu thi KHONG doc, khong chay, khong ghi gi trong do; thu lai moi phut
            while (!Halt && !KhoaDuLieu()) for (int i = 0; i < 60 && !Halt; i++) Thread.Sleep(1000);
            if (Halt) return;
            try { Init(); Loop(); } catch (Exception e) { Log("fatal: " + e); } });
        t.IsBackground = true; t.Start();
    }

    protected override void OnStop() { Halt = true; Thread.Sleep(300); }

    // ------------------------------------------------------------ tien ich
    static void Log(string s)
    {
        try
        {
            lock (LogLock)
            {
                string d = Path.Combine(Data, "log"); Directory.CreateDirectory(d);
                string f = Path.Combine(d, "agent.log");
                if (File.Exists(f) && new FileInfo(f).Length > 1048576) { try { File.Delete(f + ".1"); File.Move(f, f + ".1"); } catch { } }
                string line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + s;
                File.AppendAllText(f, line + "\r\n", Encoding.UTF8);
                lock (Ring) { Ring.Add(line); if (Ring.Count > 400) Ring.RemoveAt(0); }
                PubDirty = true;
            }
        }
        catch { }
    }

    static string S(IDictionary d, string k) { object o = d != null && d.Contains(k) ? d[k] : null; return o == null ? "" : Convert.ToString(o); }
    static int I(IDictionary d, string k, int mac) { int v; return int.TryParse(S(d, k), out v) ? v : mac; }
    static List<object> L(object o) { List<object> r = new List<object>(); IEnumerable e = o as IEnumerable; if (e != null && !(o is string)) foreach (object x in e) r.Add(x); return r; }
    static long Now() { return (long)(DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds; }

    // ------------------------------------------------------------ quyen thu muc du lieu
    // chu hop le: SYSTEM, Administrators, va tai khoan quan tri rieng da cai agent (chu cua tep trong Program Files\ConsoleSystem:
    // nguoi dung thuong khong ghi duoc vao do)
    static bool ChuDuocTin(string o)
    {
        if (o == "S-1-5-18" || o == "S-1-5-32-544") return true;
        if (o == "") return false;
        try
        {
            string prog = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "ConsoleSystem");
            if (ChuCua(prog) == o) return true;
            foreach (string f in Directory.GetFiles(prog)) if (ChuCua(f) == o) return true;
        }
        catch { }
        return false;
    }

    static string ChuCua(string p)
    {
        try
        {
            FileSystemSecurity a = Directory.Exists(p) ? (FileSystemSecurity)Directory.GetAccessControl(p, AccessControlSections.Owner) : File.GetAccessControl(p, AccessControlSections.Owner);
            return a.GetOwner(typeof(SecurityIdentifier)).Value;
        }
        catch { return ""; }
    }

    static bool ChuTin(string p) { return ChuDuocTin(ChuCua(p)); }

    static bool LaLienKet(string p)
    {
        try { return (File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0; }
        catch { return false; }
    }

    // ------------------------------------------------------------ thao tac cua dich vu SYSTEM trong thu muc Users ghi duoc (nd\) / doc duoc (pub\)
    // MOI lan xoa / ghi tep o hai thu muc nay phai qua XoaAnToan / GhiAnToan (khong goi File.Delete / File.WriteAllText truc tiep): nguoi dung thuong
    // co the dat tep, lien ket cung, thu muc ReparsePoint (junction) va doi chung giua luc kiem va luc dung.
    [StructLayout(LayoutKind.Sequential)]
    struct TT_TEP { public uint Attr, cLo, cHi, aLo, aHi, wLo, wHi, Vol, SizeHi, SizeLo, Links, IdxHi, IdxLo; }
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern IntPtr CreateFileW(string f, uint acc, uint share, IntPtr sa, uint disp, uint flags, IntPtr tpl);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetFileInformationByHandle(IntPtr h, out TT_TEP i);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern uint GetFinalPathNameByHandleW(IntPtr h, StringBuilder sb, uint len, uint flags);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetFileInformationByHandle(IntPtr h, int cls, ref byte info, uint size);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    // Moi dong canh bao chi ghi MOT lan (nguoi dung thuong khong duoc lam tran / day nhat ky bang tep dang ngo duoc vong lap xet moi giay)
    static readonly HashSet<string> DaBaoNgo = new HashSet<string>();
    static void BaoNgo(string s) { lock (DaBaoNgo) { if (DaBaoNgo.Count > 50 || !DaBaoNgo.Add(s)) return; } Log(s); }

    static string BoTienTo(string p) { return p.StartsWith("\\\\?\\") ? p.Substring(4) : p; }

    // Xoa MOT tep thuong ten `ten` truc tiep trong `thuMuc`. Mo bang CreateFile KHONG theo lien ket, kiem tren CHINH tay cam do (khong phai thu muc, khong phai
    // lien ket, 1 ten duy nhat, duong dan that cua tay cam nam dung trong thuMuc) roi danh dau xoa bang tay cam do: khong co khe giua kiem va xoa.
    // true = da xoa; false = khong co tep, hoac tep dang ngo (bo qua, khong xoa).
    static bool XoaAnToan(string thuMuc, string ten)
    {
        if (ten.IndexOfAny(new char[] { '\\', '/', ':' }) >= 0 || LaLienKet(thuMuc)) return false;
        string p = Path.Combine(thuMuc, ten);
        IntPtr h = CreateFileW(p, 0x10000 | 0x80, 7, IntPtr.Zero, 3, 0x00200000, IntPtr.Zero);      // DELETE | READ_ATTRIBUTES; OPEN_EXISTING; OPEN_REPARSE_POINT
        if (h == new IntPtr(-1)) return false;
        try
        {
            TT_TEP i;
            if (!GetFileInformationByHandle(h, out i) || (i.Attr & (0x400 | 0x10)) != 0 || i.Links != 1) { BaoNgo("bo qua tep dang ngo trong " + thuMuc + ": " + ten); return false; }
            StringBuilder sb = new StringBuilder(1024);
            uint n = GetFinalPathNameByHandleW(h, sb, 1024, 0);
            if (n == 0 || n >= 1024) return false;
            string that = BoTienTo(sb.ToString()), mong = Path.Combine(Path.GetFullPath(thuMuc), ten);
            if (!string.Equals(that, mong, StringComparison.OrdinalIgnoreCase)) { BaoNgo("bo qua tep nam ngoai thu muc mong doi: " + ten); return false; }
            byte xoa = 1;
            return SetFileInformationByHandle(h, 4, ref xoa, 1);                                      // FileDispositionInfo: xoa khi dong tay cam
        }
        finally { CloseHandle(h); }
    }

    // Ghi `noiDung` vao `thuMuc\ten` bang tep tam TAO MOI (CreateNew: khong the trung tep / lien ket nguoi khac dat san) roi doi ten de len:
    // doi ten thay chinh muc tu (ke ca lien ket), khong bao gio ghi xuyen qua lien ket.
    static void GhiAnToan(string thuMuc, string ten, byte[] noiDung)
    {
        if (LaLienKet(thuMuc)) throw new IOException("thu muc la lien ket: " + thuMuc);
        string f = Path.Combine(thuMuc, ten), t = f + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (FileStream fs = new FileStream(t, FileMode.CreateNew, FileAccess.Write, FileShare.None)) fs.Write(noiDung, 0, noiDung.Length);
            if (LaLienKet(thuMuc)) throw new IOException("thu muc doi thanh lien ket: " + thuMuc);
            if (File.Exists(f)) XoaAnToan(thuMuc, ten);
            File.Move(t, f);
        }
        catch { try { XoaAnToan(thuMuc, Path.GetFileName(t)); } catch { } throw; }
    }

    // Chi chep tep CUA QUAN TRI: tep nguoi dung thuong tao mang chu la ho. Xet chu tren dung tep da mo (khong the trao ten giua chung).
    static void Chep(string tu, string den, string ten)
    {
        string a = Path.Combine(tu, ten);
        if (!File.Exists(a) || LaLienKet(a) || LaLienKet(Path.GetDirectoryName(a))) return;
        using (FileStream fs = new FileStream(a, FileMode.Open, FileAccess.Read, FileShare.Read))
        {
            if (!ChuDuocTin(fs.GetAccessControl().GetOwner(typeof(SecurityIdentifier)).Value)) return;
            using (FileStream ra = File.Create(Path.Combine(den, ten))) fs.CopyTo(ra);
        }
    }

    // Thu muc dung duoc khi: goc cua quan tri, quyen khong ke thua va chi SYSTEM/Administrators, khong co lien ket cap mot,
    // va tmp\ , profiles\ (noi chua thu SE CHAY) khong co gi cua nguoi khac. Bao nham chi ton mot lan dung lai.
    static bool Sach()
    {
        try
        {
            if (!Directory.Exists(Data) || !ChuTin(Data)) return false;
            DirectorySecurity ds = Directory.GetAccessControl(Data, AccessControlSections.Access);
            if (!ds.AreAccessRulesProtected) return false;
            foreach (FileSystemAccessRule r in ds.GetAccessRules(true, true, typeof(SecurityIdentifier)))
                if (r.AccessControlType == AccessControlType.Allow && r.IdentityReference.Value != "S-1-5-18" && r.IdentityReference.Value != "S-1-5-32-544") return false;
            foreach (string c in Directory.GetFileSystemEntries(Data)) if (LaLienKet(c)) return false;
            foreach (string d in new string[] { "tmp", "profiles" })
            {
                string p = Path.Combine(Data, d);
                if (!Directory.Exists(p)) continue;
                if (!ChuTin(p)) return false;
                foreach (string c in Directory.GetFileSystemEntries(p)) if (LaLienKet(c) || !ChuTin(c)) return false;
            }
            return true;
        }
        catch { return false; }
    }

    // Ban cai cu dung lai thu muc nguoi dung thuong tao san: ho van la chu, tu cap lai quyen ghi duoc. Khong sua tai cho:
    // tao thu muc moi da khoa, chep sang dung vai tep can, doi ten thu muc cu sang ben (khong xoa, khong quet cay cua ho).
    static bool KhoaDuLieu()
    {
        if (LaLienKet(Data)) { MsiLog("thu muc du lieu cua agent la lien ket, agent khong chay: " + Data); return false; }
        if (!Directory.Exists(Data))
        {   // mat dien giua hai lan doi ten: ban moi dung xong (chu quan tri) nam ben canh
            try
            {
                foreach (string d in Directory.GetDirectories(Path.GetDirectoryName(Data), Path.GetFileName(Data) + ".moi-*"))
                    if (!LaLienKet(d) && ChuTin(d) && File.Exists(Path.Combine(d, "config.json"))) { Directory.Move(d, Data); break; }
            }
            catch (Exception e) { MsiLog("khong khoi phuc duoc thu muc du lieu: " + e.Message); }
        }
        if (Sach()) return true;
        string moi = Data + ".moi-" + Guid.NewGuid().ToString("N"), cu = Data + ".cu-" + Guid.NewGuid().ToString("N");
        bool daDoi = false;
        try
        {
            DirectorySecurity ds = new DirectorySecurity();
            ds.SetSecurityDescriptorSddlForm("O:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)");
            Directory.CreateDirectory(moi, ds);
            if (LaLienKet(moi) || !ChuTin(moi)) throw new Exception("khong tao duoc thu muc khoa");
            foreach (string d in new string[] { "nd", "log", "pub", "profiles", "tmp" }) Directory.CreateDirectory(Path.Combine(moi, d));
            // Profile khong chep, Console gui lai.
            foreach (string t in new string[] { "config.json", "ca.pem", "client.pfx", "passkey.json", "config.json.bak", "client.pfx.bak", "agent-user.ps1", "profiles\\state.dat", "profiles\\pending.dat" })
                Chep(Data, moi, t);
            foreach (string t in new string[] { "config.json", "ca.pem", "client.pfx" })
                if (!File.Exists(Path.Combine(moi, t))) throw new Exception(t + " thieu hoac khong thuoc quan tri, can cai lai agent");
            string icacls = Path.Combine(Environment.SystemDirectory, "icacls.exe");
            RunHidden(icacls, "\"" + Path.Combine(moi, "nd") + "\" /grant *S-1-5-32-545:(OI)(CI)(W)", 15000);    // Users:(OI)(CI)(W)
            RunHidden(icacls, "\"" + Path.Combine(moi, "pub") + "\" /grant *S-1-5-32-545:(OI)(CI)(RX)", 15000);  // Users:(OI)(CI)(RX)
            if (File.Exists(Path.Combine(moi, "agent-user.ps1"))) RunHidden(icacls, "\"" + Path.Combine(moi, "agent-user.ps1") + "\" /grant *S-1-5-32-545:(R)", 15000);
            Directory.Move(Data, cu); daDoi = true;
            for (int i = 0; ; i++)
            {
                try
                {   // ke chen thu muc vao giua hai lan doi ten: doi no di va doi ban moi vao LIEN NHAU
                    if (Directory.Exists(Data)) Directory.Move(Data, cu + "-" + i);
                    Directory.Move(moi, Data);
                    break;
                }
                catch { if (i >= 20) throw; Thread.Sleep(200); }
            }
            // ban cu con khoa rieng va mat khau cua no: xoa dung may tep do
            foreach (string t in new string[] { "client.pfx", "client.pfx.bak", "config.json", "config.json.bak" })
                try { string f = Path.Combine(cu, t); if (!LaLienKet(cu) && File.Exists(f) && !LaLienKet(f)) File.Delete(f); } catch { }
            Log("thu muc du lieu tung khong thuoc quan tri: da tao lai (ban cu: " + cu + "). Nen cai lai agent tren may nay de cap chung chi moi.");
            return true;
        }
        catch (Exception e)
        {
            MsiLog("khong khoa duoc thu muc du lieu cua agent: " + e.Message);
            if (daDoi && !Directory.Exists(Data)) { try { Directory.Move(cu, Data); daDoi = false; } catch { } }
            if (!daDoi) { try { if (Directory.Exists(moi)) Directory.Delete(moi, true); } catch { } }
            return false;
        }
    }

    static void Init()
    {
        RunHidden(Path.Combine(Environment.SystemDirectory, "schtasks.exe"), "/Delete /TN ConsoleSystemUserHelper /F", 15000);   // ban cu: tac vu nay bat cua so PowerShell
        ServicePointManager.SecurityProtocol = (SecurityProtocolType)(3072 | 12288);
        ServicePointManager.DefaultConnectionLimit = 32;
        ServicePointManager.Expect100Continue = false;
        ServicePointManager.ServerCertificateValidationCallback = ValidateServer;
        Dictionary<string, object> cfg = (Dictionary<string, object>)Js.DeserializeObject(File.ReadAllText(Path.Combine(Data, "config.json"), Encoding.UTF8));
        Url = S(cfg, "url").TrimEnd('/');
        Urls.Add(Url);
        foreach (object o in L(cfg.ContainsKey("urls") ? cfg["urls"] : null)) { string u = Convert.ToString(o).TrimEnd('/'); if (u != "" && !Urls.Contains(u)) Urls.Add(u); }
        Ca = new X509Certificate2(File.ReadAllBytes(Path.Combine(Data, "ca.pem")));
        try { Client = new X509Certificate2(File.ReadAllBytes(Path.Combine(Data, "client.pfx")), S(cfg, "pfx_pass"), X509KeyStorageFlags.MachineKeySet); }
        catch (Exception ex)
        {   // chung chi moi hong -> dung ban sao luu truoc khi doi
            Log("khong nap duoc client.pfx (" + ex.Message + "), thu ban sao luu");
            Dictionary<string, object> bak = (Dictionary<string, object>)Js.DeserializeObject(File.ReadAllText(Path.Combine(Data, "config.json.bak"), Encoding.UTF8));
            Client = new X509Certificate2(File.ReadAllBytes(Path.Combine(Data, "client.pfx.bak")), S(bak, "pfx_pass"), X509KeyStorageFlags.MachineKeySet);
        }
        Directory.CreateDirectory(Path.Combine(Data, "tmp")); Directory.CreateDirectory(Path.Combine(Data, "profiles")); Directory.CreateDirectory(Path.Combine(Data, "nd"));
        foreach (string f in Directory.GetFiles(Path.Combine(Data, "tmp"))) { try { File.Delete(f); } catch { } }
        foreach (string d in Directory.GetDirectories(Path.Combine(Data, "tmp"), "cs-shell-*")) { try { Directory.Delete(d, true); } catch { } }
        Directory.CreateDirectory(PubDir);
        Bg("pub", PubLoop);
        Log("khoi dong v" + VER + " -> " + Url);
    }

    // May chu phai la chung chi do CA da GHIM ky (khong kiem ten host: IP Console System co the doi, CA moi la goc tin cay)
    static bool ValidateServer(object s, X509Certificate cert, X509Chain chain, SslPolicyErrors err)
    {
        try
        {
            if (Ca == null || cert == null) return false;
            X509Certificate2 c2 = new X509Certificate2(cert);
            X509Chain ch = new X509Chain();
            ch.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
            ch.ChainPolicy.VerificationFlags = X509VerificationFlags.AllowUnknownCertificateAuthority;
            ch.ChainPolicy.ExtraStore.Add(Ca);
            ch.Build(c2);
            bool co = false;
            foreach (X509ChainElement e in ch.ChainElements) if (e.Certificate.Thumbprint == Ca.Thumbprint) co = true;
            if (!co) return false;
            foreach (X509ChainStatus st in ch.ChainStatus)
                if (st.Status != X509ChainStatusFlags.NoError && st.Status != X509ChainStatusFlags.UntrustedRoot && st.Status != X509ChainStatusFlags.PartialChain
                    && st.Status != X509ChainStatusFlags.RevocationStatusUnknown && st.Status != X509ChainStatusFlags.OfflineRevocation) return false;
            return true;
        }
        catch { return false; }
    }

    static HttpWebRequest Req(string path, string method, int timeoutMs)
    {
        HttpWebRequest r = (HttpWebRequest)WebRequest.Create(Url + path);
        r.Method = method; r.Timeout = timeoutMs; r.ReadWriteTimeout = timeoutMs; r.Proxy = null; r.UserAgent = "ConsoleSystemAgent/" + VER;
        r.ClientCertificates.Add(Client);
        return r;
    }

    static string PostJson(string path, object body, int timeoutMs)
    {
        byte[] data = Encoding.UTF8.GetBytes(Js.Serialize(body));
        HttpWebRequest r = Req(path, "POST", timeoutMs);
        r.ContentType = "application/json; charset=utf-8"; r.ContentLength = data.Length;
        bool nhip = path == "/uem/agent/nhip";
        if (nhip) CurReq = r;
        try
        {
            using (Stream s = r.GetRequestStream()) s.Write(data, 0, data.Length);
            using (HttpWebResponse resp = (HttpWebResponse)r.GetResponse())
            using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8)) return sr.ReadToEnd();
        }
        finally { if (nhip) CurReq = null; }
    }

    // ------------------------------------------------------------ vong chinh
    static void Loop()
    {
        Thread pf = new Thread(ProfileLoop); pf.IsBackground = true; pf.Start();
        Bg("wu", WuLoop);
        int fail = 0;
        if (Urls.Count > 1 && !Probe(Url, 4000)) RotateUrl();            // dia chi dau khong toi duoc ngay luc khoi dong -> sang dia chi du phong ngay
        while (!Halt)
        {
            try
            {
                Dictionary<string, object> body = new Dictionary<string, object>();
                body["ver"] = VER; body["host"] = Environment.MachineName; body["dang"] = RunningIds(); body["pf"] = PfVersions(); body["kq_profile"] = PfPending();
                object nd = ReadNd(); if (nd != null) body["nd"] = nd;
                WuVaoNhip(body);
                SyncReq = false;
                Dictionary<string, object> r = (Dictionary<string, object>)Js.DeserializeObject(PostJson("/uem/agent/nhip", body, 75000));
                if (fail > 0) Log("da noi lai Console System");
                fail = 0; Connected = true; LastOk = Now(); LastErr = ""; PubDirty = true;
                if (UrlIdx != 0 && Now() - UrlSwitched > 600)
                {   // dang o dia chi du phong: moi 10 phut thu quay lai dia chi chinh
                    UrlSwitched = Now();
                    if (Probe(Urls[0], 3000)) { UrlIdx = 0; Url = Urls[0]; Log("quay lai dia chi chinh " + Url); }
                }
                if (r.ContainsKey("ack_pf")) PfAck(L(r["ack_pf"]));
                WuSauNhip(r);
                if (r.ContainsKey("capnhat"))
                {   // dang cai ban va (chua qua tran) thi khong tu cap nhat: cap nhat se dung dich vu va giet tien trinh cai
                    bool dangCai; lock (WuLock) dangCai = WuDangCai(WuLay(), Now());
                    if (dangCai) { Thread.Sleep(60000); continue; }
                    SelfUpdate(r["capnhat"] as Dictionary<string, object>); continue;
                }
                if (r.ContainsKey("viec")) Handle(r["viec"] as Dictionary<string, object>);
            }
            catch (Exception e)
            {
                if (SyncReq) { SyncReq = false; Log("dong bo ngay theo yeu cau nguoi dung"); continue; }
                fail++; Connected = false; LastErr = e.Message; PubDirty = true;
                if (fail == 1 || fail % 20 == 0) Log("nhip loi (" + fail + "): " + e.Message);
                string cu = Url; RotateUrl();
                if (Url == cu) for (int i = 0; i < Math.Min(60, 5 * fail) && !Halt && !SyncReq; i++) Thread.Sleep(1000);
                if (SyncReq) { SyncReq = false; Log("dong bo ngay theo yeu cau nguoi dung"); }
            }
        }
    }

    static List<object> RunningIds() { lock (Running) { return new List<object>(Running.Keys); } }

    static void Result(string id, string o, string e, int code)
    {
        Dictionary<string, object> b = new Dictionary<string, object>();
        b["id"] = id; b["out"] = o ?? ""; b["err"] = e ?? ""; b["code"] = code;
        for (int i = 0; i < 4; i++)
        {
            try { PostJson("/uem/agent/ketqua", b, 60000); return; }
            catch (Exception ex) { Log("ketqua loi: " + ex.Message); Thread.Sleep(3000); }
        }
    }

    static void Bg(string ten, ThreadStart f) { Thread t = new Thread(f); t.IsBackground = true; t.Name = ten; t.Start(); }

    static void Handle(Dictionary<string, object> job)
    {
        string id = S(job, "id"), kieu = S(job, "kieu");
        Log("viec " + kieu + " " + id);
        try
        {
            switch (kieu)
            {
                case "ps": lock (Running) Running[id] = kieu; Bg("ps", delegate() { JobPs(id, S(job, "script"), I(job, "timeout", 3600)); }); break;
                case "tep_len": lock (Running) Running[id] = kieu; Bg("tep", delegate() { JobTepLen(id, S(job, "duong")); }); break;
                case "tep_xuong": lock (Running) Running[id] = kieu; Bg("tep", delegate() { JobTepXuong(id, S(job, "duong")); }); break;
                case "tunnel": JobTunnel(id, S(job, "tok"), I(job, "cong", 5900)); break;
                case "shell": JobShell(id, S(job, "tok"), S(job, "loai")); break;
                case "hoi_phep": lock (Running) Running[id] = kieu; Bg("phep", delegate() { JobPhep(id, S(job, "thong_bao"), I(job, "giay", 40)); }); break;
                case "doi_chung_chi": DoiChungChi(id, job); break;
                case "wu_lenh": case "wu_huy": case "wu_khoi_phuc": WuViec(job); break;     // ket qua di theo kq_wu trong nhip
                case "profile": SaveBundle(job); Result(id, "OK", "", 0); break;
                case "profile_go": try { File.Delete(Path.Combine(Data, "profiles", Safe(S(job, "pid")) + ".json")); } catch { } Result(id, "OK", "", 0); break;
                case "profile_chay": ForceRun(S(job, "pid")); Result(id, "OK", "", 0); break;
                default: Result(id, "", "kieu viec khong ho tro: " + kieu, 2); break;
            }
        }
        catch (Exception e) { Result(id, "", "Loi agent: " + e.Message, 3); lock (Running) Running.Remove(id); }
    }

    static string Safe(string s) { return Regex.Replace(s ?? "", "[^A-Za-z0-9_-]", ""); }

    // ------------------------------------------------------------ chay PowerShell
    static void RunPs(string script, int timeoutSec, out string o, out string e, out int code)
    {
        PsSlots.WaitOne();
        string f = Path.Combine(Data, "tmp", Guid.NewGuid().ToString("N") + ".ps1");
        o = ""; e = ""; code = 0;
        try
        {
            File.WriteAllText(f, "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $OutputEncoding=[Text.Encoding]::UTF8\r\n" + script, new UTF8Encoding(true));
            ProcessStartInfo psi = new ProcessStartInfo(PsExe, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + f + "\"");
            psi.UseShellExecute = false; psi.CreateNoWindow = true; psi.RedirectStandardOutput = true; psi.RedirectStandardError = true; psi.RedirectStandardInput = true;
            psi.StandardOutputEncoding = Encoding.UTF8; psi.StandardErrorEncoding = Encoding.UTF8;
            StringBuilder so = new StringBuilder(), se = new StringBuilder();
            using (Process p = Process.Start(psi))
            {
                p.StandardInput.Close();
                p.OutputDataReceived += delegate(object s, DataReceivedEventArgs a) { if (a.Data != null && so.Length < 4000000) lock (so) so.AppendLine(a.Data); };
                p.ErrorDataReceived += delegate(object s, DataReceivedEventArgs a) { if (a.Data != null && se.Length < 200000) lock (se) se.AppendLine(a.Data); };
                p.BeginOutputReadLine(); p.BeginErrorReadLine();
                if (!p.WaitForExit(Math.Max(5, timeoutSec) * 1000))
                {
                    try { Process.Start(new ProcessStartInfo("taskkill", "/T /F /PID " + p.Id) { CreateNoWindow = true, UseShellExecute = false }).WaitForExit(10000); } catch { }
                    code = -1; lock (se) se.AppendLine("Het thoi gian cho phep (" + timeoutSec + " giay)");
                }
                else { p.WaitForExit(); code = p.ExitCode; }
            }
            lock (so) o = so.ToString(); lock (se) e = se.ToString().Trim();
        }
        catch (Exception ex) { e = "Khong chay duoc PowerShell: " + ex.Message; code = -2; }
        finally { try { File.Delete(f); } catch { } PsSlots.Release(); }
    }

    static void JobPs(string id, string script, int timeout)
    {
        string o, e; int c;
        try { RunPs(script, timeout, out o, out e, out c); Result(id, o, e, c); }
        finally { lock (Running) Running.Remove(id); }
    }

    // ------------------------------------------------------------ chuyen file dang luong
    static void JobTepLen(string id, string duong)
    {
        try
        {
            HttpWebRequest r = Req("/uem/agent/tep/" + Safe(id), "PUT", 3600000);
            r.SendChunked = true; r.AllowWriteStreamBuffering = false; r.ContentType = "application/octet-stream";
            long n;
            using (FileStream fs = File.OpenRead(duong)) { n = fs.Length; using (Stream s = r.GetRequestStream()) fs.CopyTo(s, 262144); }
            using (HttpWebResponse resp = (HttpWebResponse)r.GetResponse()) { }
            Result(id, "OK " + n, "", 0);
        }
        catch (Exception e) { Result(id, "", "Khong tai len duoc: " + e.Message, 1); }
        finally { lock (Running) Running.Remove(id); }
    }

    static void JobTepXuong(string id, string duong)
    {
        string tam = duong + ".cs-tmp";
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(duong));
            HttpWebRequest r = Req("/uem/agent/tep/" + Safe(id), "GET", 3600000);
            long n = 0;
            using (HttpWebResponse resp = (HttpWebResponse)r.GetResponse())
            using (Stream rs = resp.GetResponseStream())
            using (FileStream fs = File.Create(tam)) { rs.CopyTo(fs, 262144); n = fs.Length; }
            if (File.Exists(duong)) File.Delete(duong);
            File.Move(tam, duong);
            Result(id, "OK " + n, "", 0);
        }
        catch (Exception e) { try { File.Delete(tam); } catch { } Result(id, "", "Khong tai xuong duoc: " + e.Message, 1); }
        finally { lock (Running) Running.Remove(id); }
    }

    // ------------------------------------------------------------ tunnel VNC di nguoc qua TLS
    static void JobTunnel(string id, string tok, int cong)
    {
        string ws = Url.Replace("https://", "wss://") + "/uem-agent-ws/" + Safe(tok);
        Bg("tunnel", delegate()
        {
            try
            {
                using (ClientWebSocket w = new ClientWebSocket())
                using (TcpClient tcp = new TcpClient())
                {
                    w.Options.ClientCertificates.Add(Client);
                    w.Options.AddSubProtocol("binary");
                    w.Options.KeepAliveInterval = TimeSpan.FromSeconds(30);
                    CancellationTokenSource cts = new CancellationTokenSource();
                    tcp.Connect("127.0.0.1", cong); Log("tunnel: da noi VNC 127.0.0.1:" + cong);
                    w.ConnectAsync(new Uri(ws), cts.Token).Wait(20000);
                    if (w.State != WebSocketState.Open) throw new Exception("khong mo duoc WebSocket (" + w.State + ")");
                    Log("tunnel: da noi " + ws);
                    NetworkStream ns = tcp.GetStream();
                    Thread t1 = new Thread(delegate()
                    {
                        try { byte[] b = new byte[65536]; int n; while ((n = ns.Read(b, 0, b.Length)) > 0) w.SendAsync(new ArraySegment<byte>(b, 0, n), WebSocketMessageType.Binary, true, cts.Token).Wait(); }
                        catch { }
                        try { cts.Cancel(); } catch { }
                    });
                    t1.IsBackground = true; t1.Start();
                    byte[] rb = new byte[65536];
                    while (w.State == WebSocketState.Open && !cts.IsCancellationRequested)
                    {
                        WebSocketReceiveResult rr = w.ReceiveAsync(new ArraySegment<byte>(rb), cts.Token).Result;
                        if (rr.MessageType == WebSocketMessageType.Close) break;
                        if (rr.Count > 0) ns.Write(rb, 0, rr.Count);
                    }
                    try { tcp.Close(); } catch { }
                }
            }
            catch (Exception e) { Log("tunnel dong: " + e.GetBaseException().GetType().Name + ": " + e.GetBaseException().Message); }
        });
        Result(id, "OK", "", 0);
    }

    // ------------------------------------------------------------ cua so dong lenh truc tiep (cmd / PowerShell)
    // Mo 1 tien trinh cmd.exe hoac powershell.exe (quyen SYSTEM), noi stdin/stdout qua WebSocket nguoc (mTLS) ve Console System:
    // trinh duyet go dong nao thi gui vao stdin, ket qua chay ra tung khuc ngay (khong doi lenh xong). Dong WebSocket -> diet tien trinh.
    static void JobShell(string id, string tok, string loai)
    {
        string ws = Url.Replace("https://", "wss://") + "/uem-agent-ws/" + Safe(tok);
        bool ps = loai == "powershell";
        Bg("shell", delegate()
        {
            Process p = null;
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                // Ca hai chay trong cmd da "chcp 65001": PowerShell ke thua bang ma UTF-8 cua console an -> tieng Viet vao/ra dung.
                psi.FileName = Path.Combine(Environment.SystemDirectory, "cmd.exe");
                psi.Arguments = ps ? "/Q /C chcp 65001 >nul & \"" + Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe") + "\" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command -"
                                   : "/Q /K chcp 65001 >nul";
                psi.UseShellExecute = false; psi.CreateNoWindow = true;
                psi.RedirectStandardInput = true; psi.RedirectStandardOutput = true; psi.RedirectStandardError = true;
                psi.WorkingDirectory = Environment.GetEnvironmentVariable("SystemDrive") + "\\";
                using (ClientWebSocket w = new ClientWebSocket())
                {
                    w.Options.ClientCertificates.Add(Client);
                    w.Options.AddSubProtocol("binary");
                    w.Options.KeepAliveInterval = TimeSpan.FromSeconds(30);
                    CancellationTokenSource cts = new CancellationTokenSource();
                    w.ConnectAsync(new Uri(ws), cts.Token).Wait(20000);
                    if (w.State != WebSocketState.Open) throw new Exception("khong mo duoc WebSocket (" + w.State + ")");
                    p = Process.Start(psi);
                    Log("shell: " + (ps ? "powershell" : "cmd") + " pid " + p.Id);
                    object khoaGui = new object();
                    Action<byte[], int> gui = delegate(byte[] b, int n)
                    {
                        lock (khoaGui) { try { w.SendAsync(new ArraySegment<byte>(b, 0, n), WebSocketMessageType.Binary, true, cts.Token).Wait(); } catch { cts.Cancel(); } }
                    };
                    Stream[] ra = new Stream[] { p.StandardOutput.BaseStream, p.StandardError.BaseStream };
                    foreach (Stream st in ra)
                    {
                        Stream s1 = st;
                        Thread t = new Thread(delegate()
                        {
                            try { byte[] b = new byte[8192]; int n; while ((n = s1.Read(b, 0, b.Length)) > 0) gui(b, n); } catch { }
                        });
                        t.IsBackground = true; t.Start();
                    }
                    Process pp = p;
                    Thread cho = new Thread(delegate() { try { pp.WaitForExit(); Thread.Sleep(300); } catch { } try { cts.Cancel(); } catch { } });
                    cho.IsBackground = true; cho.Start();
                    Stream vao = p.StandardInput.BaseStream;
                    if (ps)
                    {
                        byte[] dau = Encoding.UTF8.GetBytes("$OutputEncoding=[Text.Encoding]::UTF8; Write-Host -NoNewline ('PS ' + (Get-Location).Path + '> ')\n");
                        vao.Write(dau, 0, dau.Length); vao.Flush();
                    }
                    byte[] rb = new byte[65536];
                    MemoryStream dong = new MemoryStream(); string thuMuc = null; int soTep = 0;
                    try {
                    while (w.State == WebSocketState.Open && !cts.IsCancellationRequested)
                    {
                        WebSocketReceiveResult rr = w.ReceiveAsync(new ArraySegment<byte>(rb), cts.Token).Result;
                        if (rr.MessageType == WebSocketMessageType.Close) break;
                        if (rr.Count <= 0) continue;
                        if (!ps)
                        {
                            // cmd doc stdin (pipe) tung byte roi doi bang ma trang: dong co chu co dau (UTF-8 nhieu byte) bi vo thanh U+FFFD,
                            // du da "chcp 65001". Nen dong co ky tu >= 0x80 ghi ra tep .cmd UTF-8 (khong BOM) roi bao cmd "call" tep do (cmd doc tep
                            // theo ma trang 65001 dung); dong thuan ASCII van di thang vao stdin nhu cu.
                            for (int i = 0; i < rr.Count; i++)
                            {
                                byte c = rb[i]; dong.WriteByte(c);
                                if (c != 10) continue;
                                byte[] dl = dong.ToArray(); dong.SetLength(0);
                                bool coDau = false; foreach (byte x in dl) if (x >= 0x80) { coDau = true; break; }
                                if (coDau)
                                {
                                    try
                                    {
                                        if (thuMuc == null) { thuMuc = Path.Combine(Data, "tmp", "cs-shell-" + Guid.NewGuid().ToString("N")); Directory.CreateDirectory(thuMuc); }
                                        string tep = Path.Combine(thuMuc, (++soTep) + ".cmd");
                                        List<byte> noiDung = new List<byte>(dl); noiDung.InsertRange(0, Encoding.ASCII.GetBytes("@echo off\r\n"));
                                        File.WriteAllBytes(tep, noiDung.ToArray());
                                        dl = Encoding.UTF8.GetBytes("call \"" + tep + "\"\r\n");
                                    }
                                    catch (Exception e2) { Log("shell: khong ghi duoc tep lenh: " + e2.Message); }
                                }
                                vao.Write(dl, 0, dl.Length);
                            }
                            // phan chua du dong: chi gom ky tu dieu khien (vd Ctrl+C = 0x03) thi chuyen luon; con lai doi du dong (khong chat doi 1 dong)
                            byte[] du = dong.ToArray(); bool chiDieuKhien = du.Length > 0; foreach (byte x in du) if (x >= 0x20) { chiDieuKhien = false; break; }
                            if (chiDieuKhien) { vao.Write(du, 0, du.Length); dong.SetLength(0); }
                            vao.Flush();
                            continue;
                        }
                        vao.Write(rb, 0, rr.Count);
                        if (ps && rb[rr.Count - 1] == 10)          // PowerShell khong tu in dau nhac khi doc stdin -> tu in sau moi dong
                        {
                            byte[] nh = Encoding.UTF8.GetBytes("Write-Host -NoNewline ('PS ' + (Get-Location).Path + '> ')\n");
                            vao.Write(nh, 0, nh.Length);
                        }
                        vao.Flush();
                    }
                    } finally { if (thuMuc != null) { try { Directory.Delete(thuMuc, true); } catch { } } }
                }
            }
            catch (Exception e) { Log("shell dong: " + e.GetBaseException().GetType().Name + ": " + e.GetBaseException().Message); }
            finally
            {
                if (p != null)
                {
                    try { if (!p.HasExited) Process.Start(new ProcessStartInfo("taskkill.exe", "/T /F /PID " + p.Id) { UseShellExecute = false, CreateNoWindow = true }).WaitForExit(5000); } catch { }
                }
            }
        });
        Result(id, "OK", "", 0);
    }

    // ------------------------------------------------------------ xin phep nguoi dang dung may
    [DllImport("wtsapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool WTSSendMessage(IntPtr hServer, int sessionId, string title, int titleLen, string msg, int msgLen, int style, int timeout, out int response, bool wait);
    [DllImport("kernel32.dll")] static extern uint WTSGetActiveConsoleSessionId();

    static void JobPhep(string id, string tb, int giay)
    {
        try
        {
            uint sid = WTSGetActiveConsoleSessionId();
            if (sid == 0xFFFFFFFF) { Result(id, "KHONG_CO_PHIEN", "", 0); return; }
            int resp;
            string tieu = "Console System";
            bool ok = WTSSendMessage(IntPtr.Zero, (int)sid, tieu, tieu.Length * 2, tb, tb.Length * 2, 0x4 | 0x20 | 0x40000, giay, out resp, true);   // do dai tinh bang BYTE (Unicode)
            Result(id, !ok ? "KHONG_CO_PHIEN" : (resp == 6 ? "CHO_PHEP" : (resp == 7 ? "TU_CHOI" : "HET_GIO")), "", 0);
        }
        catch (Exception e) { Result(id, "", e.Message, 1); }
        finally { lock (Running) Running.Remove(id); }
    }

    // ------------------------------------------------------------ du lieu tro ly phien nguoi dung
    static object ReadNd()
    {
        try
        {
            string d = Path.Combine(Data, "nd"); FileInfo best = null;
            foreach (string f in Directory.GetFiles(d, "*.json")) { FileInfo fi = new FileInfo(f); if (fi.Length < 400000 && (best == null || fi.LastWriteTimeUtc > best.LastWriteTimeUtc)) best = fi; }
            if (best == null || best.LastWriteTimeUtc.Ticks <= NdSent || (DateTime.UtcNow - best.LastWriteTimeUtc).TotalHours > 8) return null;
            object o = Js.DeserializeObject(File.ReadAllText(best.FullName, Encoding.UTF8));
            NdSent = best.LastWriteTimeUtc.Ticks; return o;
        }
        catch { return null; }
    }

    // ------------------------------------------------------------ PROFILE TU TRI
    static Dictionary<string, object> LoadJson(string f) { try { return (Dictionary<string, object>)Js.DeserializeObject(File.ReadAllText(f, Encoding.UTF8)); } catch { return null; } }
    static void SaveJson(string f, object o) { GhiAnToan(Path.GetDirectoryName(f), Path.GetFileName(f), new UTF8Encoding(false).GetBytes(Js.Serialize(o))); }
    static string PfDir { get { return Path.Combine(Data, "profiles"); } }
    static string StateFile { get { return Path.Combine(PfDir, "state.dat"); } }
    static string PendFile { get { return Path.Combine(PfDir, "pending.dat"); } }
    static HashSet<string> Force = new HashSet<string>();

    static Dictionary<string, object> PfVersions()
    {
        Dictionary<string, object> r = new Dictionary<string, object>();
        try { foreach (string f in Directory.GetFiles(PfDir, "*.json")) { Dictionary<string, object> b = LoadJson(f); if (b != null) r[S(b, "pid")] = S(b, "ver"); } } catch { }
        return r;
    }

    static void SaveBundle(Dictionary<string, object> job)
    {
        string pid = Safe(S(job, "pid"));
        lock (PfLock)
        {
            SaveJson(Path.Combine(PfDir, pid + ".json"), job);
            Force.Add(pid);
        }
    }

    static void ForceRun(string pid) { lock (PfLock) Force.Add(Safe(pid)); }

    static List<object> PfPending() { lock (PfLock) { Dictionary<string, object> d = LoadJson(PendFile); return d == null ? new List<object>() : L(d["ds"]); } }

    static void PfAck(List<object> acks)
    {
        lock (PfLock)
        {
            Dictionary<string, object> d = LoadJson(PendFile); if (d == null) return;
            List<object> giu = new List<object>();
            foreach (object o in L(d["ds"])) { Dictionary<string, object> k = (Dictionary<string, object>)o; bool xong = false; foreach (object a in acks) if (Convert.ToString(a) == S(k, "pid") + "|" + S(k, "luc")) xong = true; if (!xong) giu.Add(o); }
            Dictionary<string, object> nd = new Dictionary<string, object>(); nd["ds"] = giu; SaveJson(PendFile, nd);
        }
    }

    static void ProfileLoop()
    {
        Thread.Sleep(45000);
        while (!Halt)
        {
            try
            {
                foreach (string f in Directory.GetFiles(PfDir, "*.json"))
                {
                    if (Halt) break;
                    string ten = Path.GetFileName(f); if (ten == "state.dat" || ten == "pending.dat") continue;
                    Dictionary<string, object> b = LoadJson(f); if (b == null) continue;
                    string pid = S(b, "pid"); long chuky = Math.Max(5, I(b, "chu_ky", 30)) * 60;
                    Dictionary<string, object> st; lock (PfLock) { st = LoadJson(StateFile) ?? new Dictionary<string, object>(); }
                    Dictionary<string, object> mine = st.ContainsKey(pid) ? (Dictionary<string, object>)st[pid] : null;
                    bool ep; lock (PfLock) { ep = Force.Remove(pid); }
                    long last = mine == null ? 0 : (long)Convert.ToDouble(S(mine, "last_run"));
                    if (ep || mine == null || Now() - last >= chuky) RunBundle(b, st);
                }
            }
            catch (Exception e) { Log("profile loi: " + e.Message); }
            for (int i = 0; i < 20 && !Halt; i++) Thread.Sleep(1000);
        }
    }

    static void RunBundle(Dictionary<string, object> b, Dictionary<string, object> st)
    {
        string pid = S(b, "pid"), ver = S(b, "ver");
        Dictionary<string, object> mine = st.ContainsKey(pid) ? (Dictionary<string, object>)st[pid] : new Dictionary<string, object>();
        Dictionary<string, object> old = mine.ContainsKey("tasks") ? (Dictionary<string, object>)mine["tasks"] : new Dictionary<string, object>();
        Dictionary<string, object> res = new Dictionary<string, object>();
        long t0 = Now(); bool dung = false; int loi = 0, lam = 0;
        Log("ap profile " + pid);
        foreach (object o in L(b["tasks"]))
        {
            Dictionary<string, object> t = (Dictionary<string, object>)o; string tid = S(t, "id");
            Dictionary<string, object> cu = old.ContainsKey(tid) ? (Dictionary<string, object>)old[tid] : null;
            Dictionary<string, object> r = new Dictionary<string, object>();
            if (dung) { r["tt"] = "bo_qua"; r["tb"] = "Bo qua vi tac vu truoc bi loi."; r["luc"] = Now(); res[tid] = r; continue; }
            string tv = S(t, "ver");
            if (S(t, "loai") == "powershell" && S(t, "mot_lan") == "True" && cu != null && S(cu, "ok_ver") == tv && tv != "")
            { r["tt"] = "da_chay_truoc"; r["tb"] = "Da chay thanh cong truoc do (che do mot lan)."; r["luc"] = S(cu, "luc"); r["ok_ver"] = tv; res[tid] = r; continue; }
            string o2, e2; int c2;
            RunPs(S(t, "script"), I(t, "timeout", 3600), out o2, out e2, out c2);
            string tt, tb;
            if (S(t, "loai") == "powershell") { if (e2 != "" || c2 != 0) { tt = "loi"; tb = "Script bao loi: " + (e2 != "" ? e2 : "ma " + c2); } else { tt = "da_lam"; tb = ("Chay xong. " + o2.Trim()); } }
            else
            {
                Match m = Regex.Match(o2, "ST=(DA_DAT|DA_LAM|LOI)[ \\t]*([^\\r\\n]*)");
                if (!m.Success) { tt = "loi"; tb = "Khong nhan duoc ket qua. " + (e2 != "" ? e2 : o2.Trim()); }
                else { tt = m.Groups[1].Value == "DA_DAT" ? "da_dat" : (m.Groups[1].Value == "DA_LAM" ? "da_lam" : "loi"); tb = m.Groups[2].Value.Trim(); }
            }
            if (tb.Length > 400) tb = tb.Substring(0, 400);
            r["tt"] = tt; r["tb"] = tb; r["luc"] = Now(); r["ok_ver"] = tt != "loi" ? tv : (cu != null && S(cu, "ok_ver") == tv ? tv : "");
            res[tid] = r;
            if (tt == "da_lam") lam++;
            if (tt == "loi") { loi++; if (S(t, "bo_qua_loi") != "True") dung = true; }
        }
        Dictionary<string, object> ns = new Dictionary<string, object>();
        ns["last_run"] = t0; ns["tasks"] = res; ns["ver"] = ver;
        lock (PfLock)
        {
            Dictionary<string, object> st2 = LoadJson(StateFile) ?? new Dictionary<string, object>(); st2[pid] = ns; SaveJson(StateFile, st2);
            Dictionary<string, object> pd = LoadJson(PendFile) ?? new Dictionary<string, object>(); List<object> ds = pd.ContainsKey("ds") ? L(pd["ds"]) : new List<object>();
            List<object> nds = new List<object>(); foreach (object x in ds) if (S((Dictionary<string, object>)x, "pid") != pid) nds.Add(x);
            Dictionary<string, object> k = new Dictionary<string, object>();
            k["pid"] = pid; k["ver"] = ver; k["luc"] = Now(); k["trang_thai"] = loi > 0 ? "loi" : "ok"; k["lam"] = lam; k["loi"] = loi; k["tasks"] = res;
            nds.Add(k); if (nds.Count > 40) nds.RemoveAt(0);
            Dictionary<string, object> np = new Dictionary<string, object>(); np["ds"] = nds; SaveJson(PendFile, np);
        }
    }

    // ------------------------------------------------------------ doi chung chi khach (gia han, hoac cap lai do nguoi quan tri)
    static void DoiChungChi(string id, Dictionary<string, object> job)
    {
        try
        {
            byte[] pfx = Convert.FromBase64String(S(job, "pfx")); string mk = S(job, "pfx_pass");
            new X509Certificate2(pfx, mk, X509KeyStorageFlags.MachineKeySet);          // thu nap duoc roi moi thay (hong thi bao loi, giu chung chi cu)
            string pf = Path.Combine(Data, "client.pfx"), cf = Path.Combine(Data, "config.json");
            File.Copy(pf, pf + ".bak", true); File.Copy(cf, cf + ".bak", true);
            Dictionary<string, object> cfg = (Dictionary<string, object>)Js.DeserializeObject(File.ReadAllText(cf, Encoding.UTF8));
            cfg["pfx_pass"] = mk;
            File.WriteAllBytes(pf, pfx); File.WriteAllText(cf, Js.Serialize(cfg), new UTF8Encoding(true));
            Result(id, "OK", "", 0);
            Log("da doi chung chi khach, khoi dong lai dich vu");
            Process.Start(new ProcessStartInfo(PsExe, "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command \"Start-Sleep 3; Restart-Service ConsoleSystemAgent -Force\"") { UseShellExecute = false, CreateNoWindow = true });
        }
        catch (Exception e) { Result(id, "", "Khong doi duoc chung chi: " + e.Message, 1); }
    }



    // ------------------------------------------------------------ nhieu dia chi server (du phong) + chan doan
    static bool Probe(string url, int ms)
    {
        try
        {
            Uri u = new Uri(url);
            using (TcpClient c = new TcpClient())
            {
                IAsyncResult ar = c.BeginConnect(u.Host, u.Port, null, null);
                if (!ar.AsyncWaitHandle.WaitOne(ms, false)) return false;
                c.EndConnect(ar); return true;
            }
        }
        catch { return false; }
    }

    static void RotateUrl()
    {
        if (Urls.Count < 2) return;
        for (int i = 1; i < Urls.Count; i++)
        {
            int k = (UrlIdx + i) % Urls.Count;
            if (Probe(Urls[k], 4000)) { UrlIdx = k; Url = Urls[k]; UrlSwitched = Now(); Log("chuyen sang dia chi " + (k == 0 ? "chinh " : "du phong ") + Url); return; }
        }
    }

    static void DiagAdd(List<object> it, string ten, string tt, string gc)
    {
        Dictionary<string, object> d = new Dictionary<string, object>(); d["ten"] = ten; d["tt"] = tt; d["gc"] = gc; it.Add(d);
    }

    static void WriteDiag(List<object> it, bool dang, long bd)
    {
        Dictionary<string, object> d = new Dictionary<string, object>(); d["dang"] = dang; d["luc_bd"] = bd; d["luc"] = Now(); d["muc"] = it;
        SaveJson(Path.Combine(PubDir, "diag.json"), d);
    }

    // Kiem tra tung buoc va ghi pub\diag.json (khay doc). Chay trong dich vu (SYSTEM) vi nguoi dung khong doc duoc chung chi/cau hinh.
    static void RunDiag()
    {
        if (DiagRunning) return;
        DiagRunning = true; long bd = Now();
        List<object> it = new List<object>();
        try
        {
            WriteDiag(it, true, bd);
            TimeSpan up = DateTime.UtcNow - Started;
            DiagAdd(it, "Dịch vụ agent", "ok", "Phiên bản " + VER + ", chạy được " + (int)up.TotalMinutes + " phút, tài khoản " + WindowsIdentity.GetCurrent().Name);
            if (Client == null) DiagAdd(it, "Chứng chỉ của máy", "loi", "Chưa nạp được chứng chỉ máy (client.pfx).");
            else
            {
                double days = (Client.NotAfter - DateTime.Now).TotalDays;
                string gc = "Hết hạn " + Client.NotAfter.ToString("dd/MM/yyyy") + " (còn " + (int)days + " ngày), " + (Client.HasPrivateKey ? "có khóa riêng" : "THIẾU khóa riêng");
                DiagAdd(it, "Chứng chỉ của máy", days < 0 || !Client.HasPrivateKey ? "loi" : (days < 20 ? "canhbao" : "ok"), gc + (days < 60 && days >= 0 ? ". Agent sẽ tự xin chứng chỉ mới khi còn dưới 60 ngày và kết nối được server." : ""));
            }
            DiagAdd(it, "CA của Console System", Ca == null ? "loi" : "ok", Ca == null ? "Thiếu ca.pem." : "Đã ghim CA, dấu vân tay " + Ca.Thumbprint.Substring(0, 16) + "...");
            long skew = long.MinValue; int stt = 0;
            foreach (string u in Urls)
            {
                stt++; string nhan = "Server " + u.Replace("https://", "") + (stt == 1 ? " (chính)" : " (dự phòng)") + (u == Url ? " *" : "");
                Uri uri; try { uri = new Uri(u); } catch { DiagAdd(it, nhan, "loi", "Địa chỉ không hợp lệ."); WriteDiag(it, true, bd); continue; }
                string host = uri.Host; System.Net.IPAddress ip0;
                if (!System.Net.IPAddress.TryParse(host, out ip0))
                {
                    try { System.Net.IPAddress[] ips = Dns.GetHostAddresses(host); List<string> ls = new List<string>(); foreach (System.Net.IPAddress a in ips) ls.Add(a.ToString()); DiagAdd(it, nhan + ": phân giải tên", "ok", host + " = " + string.Join(", ", ls.ToArray())); }
                    catch (Exception e) { DiagAdd(it, nhan + ": phân giải tên", "loi", "Không phân giải được " + host + ": " + e.Message + ". Kiểm tra DNS hoặc mạng."); WriteDiag(it, true, bd); continue; }
                }
                DateTime t0 = DateTime.UtcNow;
                if (!Probe(u, 5000)) { DiagAdd(it, nhan + ": cổng " + uri.Port, "loi", "Không mở được kết nối TCP tới cổng " + uri.Port + " (tường lửa, chuyển cổng chưa đúng, hoặc server tắt)."); WriteDiag(it, true, bd); continue; }
                DiagAdd(it, nhan + ": cổng " + uri.Port, "ok", "Mở được kết nối TCP (" + (int)(DateTime.UtcNow - t0).TotalMilliseconds + " ms)." + (u == Url ? " Đây là địa chỉ agent đang dùng." : ""));
                try
                {
                    t0 = DateTime.UtcNow;
                    HttpWebRequest r = (HttpWebRequest)WebRequest.Create(u + "/uem/agent/ping");
                    r.Method = "GET"; r.Timeout = 10000; r.ReadWriteTimeout = 10000; r.Proxy = null; r.ClientCertificates.Add(Client); r.UserAgent = "ConsoleSystemAgent/" + VER;
                    string body; using (HttpWebResponse resp = (HttpWebResponse)r.GetResponse()) using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8)) body = sr.ReadToEnd();
                    Dictionary<string, object> pj = (Dictionary<string, object>)Js.DeserializeObject(body);
                    long gio; long.TryParse(S(pj, "gio"), out gio); if (skew == long.MinValue && gio > 0) skew = Now() - gio;
                    DiagAdd(it, nhan + ": xác thực hai chiều (mTLS)", "ok", "Server tin chứng chỉ của máy, agent tin server (" + (int)(DateTime.UtcNow - t0).TotalMilliseconds + " ms). Server bản " + S(pj, "ban") + ".");
                }
                catch (WebException we)
                {
                    HttpWebResponse hr = we.Response as HttpWebResponse; string gc;
                    if (hr != null && (int)hr.StatusCode == 403) gc = "Server từ chối chứng chỉ của máy (đã bị thu hồi hoặc chưa ghi danh). Cần cài lại agent bằng file mới.";
                    else if (we.Status == WebExceptionStatus.TrustFailure || we.Status == WebExceptionStatus.SecureChannelFailure) gc = "Không thiết lập được TLS: chứng chỉ server không do CA đã ghim ký, hoặc đồng hồ máy sai nhiều. " + we.Message;
                    else gc = we.Message;
                    DiagAdd(it, nhan + ": xác thực hai chiều (mTLS)", "loi", gc);
                }
                catch (Exception e) { DiagAdd(it, nhan + ": xác thực hai chiều (mTLS)", "loi", e.Message); }
                WriteDiag(it, true, bd);
            }
            if (skew != long.MinValue) DiagAdd(it, "Đồng hồ của máy", Math.Abs(skew) > 300 ? "canhbao" : "ok", Math.Abs(skew) > 300 ? "Lệch " + skew + " giây so với server. Giờ sai nhiều có thể làm TLS thất bại." : "Lệch " + skew + " giây so với server.");
            long ago = Now() - LastOk;
            DiagAdd(it, "Nhịp báo cáo gần nhất", Connected ? "ok" : "loi", Connected ? "Nối được server, nhịp gần nhất " + ago + " giây trước, đang dùng " + Url + "." : "Đang mất kết nối" + (LastErr != "" ? ": " + LastErr : "") + (LastOk > 0 ? ". Lần nối được gần nhất cách đây " + (ago / 60) + " phút." : ""));
            int np = 0; try { np = Directory.GetFiles(PfDir, "*.json").Length; } catch { }
            DiagAdd(it, "Profile (policy) lưu trên máy", "ok", np + " profile; tự áp dụng theo chu kỳ kể cả khi mất kết nối server.");
            try
            {
                DriveInfo di = new DriveInfo(Path.GetPathRoot(Data)); double gb = di.AvailableFreeSpace / 1073741824.0;
                DiagAdd(it, "Dung lượng ổ " + di.Name, gb < 0.2 ? "loi" : (gb < 1 ? "canhbao" : "ok"), "Còn trống " + gb.ToString("0.0") + " GB.");
            }
            catch { }
            DiagAdd(it, "Passkey gỡ cài đặt", "ok", File.Exists(Path.Combine(Data, "passkey.json")) ? "Đã đặt: gỡ agent cần nhập passkey." : "Không đặt: gỡ agent không cần passkey.");
        }
        catch (Exception e) { DiagAdd(it, "Chẩn đoán", "loi", "Lỗi khi chẩn đoán: " + e.Message); }
        finally { WriteDiag(it, false, bd); DiagRunning = false; }
    }

    // ------------------------------------------------------------ thu muc cong khai cho bieu tuong khay (nguoi dung doc duoc)
    static string PubDir { get { return Path.Combine(Data, "pub"); } }
    static string NdDir { get { return Path.Combine(Data, "nd"); } }

    static void PubLoop()
    {
        long lastStatus = 0;
        while (!Halt)
        {
            try
            {
                if (File.Exists(Path.Combine(NdDir, "sync.flag")) && XoaAnToan(NdDir, "sync.flag"))
                {
                    SyncReq = true; HttpWebRequest r = CurReq; if (r != null) { try { r.Abort(); } catch { } }
                }
                if (File.Exists(Path.Combine(NdDir, "diag.flag")) && XoaAnToan(NdDir, "diag.flag") && !DiagRunning) Bg("diag", RunDiag);
                if (PubDirty || Now() - lastStatus >= 5)
                {
                    PubDirty = false; lastStatus = Now();
                    string txt; lock (Ring) txt = string.Join("\r\n", Ring.ToArray());
                    byte[] u8 = Encoding.UTF8.GetBytes(txt), lg = new byte[u8.Length + 3]; lg[0] = 0xEF; lg[1] = 0xBB; lg[2] = 0xBF; Buffer.BlockCopy(u8, 0, lg, 3, u8.Length); GhiAnToan(PubDir, "log.txt", lg);
                    Dictionary<string, object> st = new Dictionary<string, object>();
                    st["ver"] = VER; st["ket_noi"] = Connected; st["luc_ok"] = LastOk; st["loi"] = LastErr; st["server"] = Url; st["luc"] = Now(); st["so_dia_chi"] = Urls.Count;
                    st["passkey"] = File.Exists(Path.Combine(Data, "passkey.json"));
                    SaveJson(Path.Combine(PubDir, "status.json"), st);
                }
            }
            catch { }
            Thread.Sleep(1000);
        }
    }

    // ------------------------------------------------------------ passkey (PBKDF2-SHA1, dinh dang p1:so-vong:muoi-hex:bam-hex)
    static byte[] HexB(string h) { byte[] b = new byte[h.Length / 2]; for (int i = 0; i < b.Length; i++) b[i] = Convert.ToByte(h.Substring(i * 2, 2), 16); return b; }
    static string HexS(byte[] b) { StringBuilder sb = new StringBuilder(); foreach (byte x in b) sb.Append(x.ToString("x2")); return sb.ToString(); }

    static bool PkOk(string pk, string pw)
    {
        try
        {
            string[] p = pk.Split(':');
            if (p.Length != 4 || p[0] != "p1") return false;
            using (Rfc2898DeriveBytes d = new Rfc2898DeriveBytes(pw, HexB(p[2]), int.Parse(p[1])))
            {
                string h = HexS(d.GetBytes(32)); int diff = h.Length ^ p[3].Length;
                for (int i = 0; i < h.Length && i < p[3].Length; i++) diff |= h[i] ^ p[3][i];
                return diff == 0;
            }
        }
        catch { return false; }
    }

    static string LocalPk()
    {
        try
        {
            string f = Path.Combine(Data, "passkey.json");
            if (!ChuTin(f)) return "";   // tep do nguoi dung thuong dat san khong duoc quyet dinh passkey
            Dictionary<string, object> d = LoadJson(f);
            return d == null ? "" : S(d, "pk");
        }
        catch { return ""; }
    }

    static void MsiLog(string s)
    {
        try { File.AppendAllText(Path.Combine(Environment.GetEnvironmentVariable("windir"), "Temp\\cs-agent-msi.log"), DateTime.Now.ToString("s") + " " + s + "\r\n"); } catch { }
    }

    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);

    // Dua hop thoai len TREN CUNG va giu phim nhap: khi bam dup MSI, cua so "Please wait while Windows configures..." cua Windows Installer
    // hien sau va che hop thoai, nguoi dung khong thay -> cai dat nhu bi treo (A8, 2.0.6). Nhan Alt gia de Windows cho phep chiem tieu diem.
    static void LenTren(Form f)
    {
        try
        {
            SetWindowPos(f.Handle, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040);   // HWND_TOPMOST, NOSIZE | NOMOVE | SHOWWINDOW
            keybd_event(0x12, 0, 0, UIntPtr.Zero); keybd_event(0x12, 0, 2, UIntPtr.Zero);        // VK_MENU nhan roi nha
            SetForegroundWindow(f.Handle);
            f.Activate();
        }
        catch { }
    }

    // Hop thoai nhap passkey (che ky tu). Tra ve null neu bam Huy hoac het gio (giay) - khong de MSI cho mai.
    static string Prompt(string title, string text, int gioiHanGiay)
    {
        using (Form f = new Form())
        {
            f.Text = title; f.FormBorderStyle = FormBorderStyle.FixedDialog; f.StartPosition = FormStartPosition.CenterScreen; f.MaximizeBox = false; f.MinimizeBox = false;
            f.ClientSize = new Size(420, 150); f.TopMost = true; f.ShowInTaskbar = true;
            Label l = new Label(); l.Text = text; l.Left = 14; l.Top = 14; l.Width = 392; l.Height = 36;
            TextBox t = new TextBox(); t.Left = 14; t.Top = 56; t.Width = 392; t.UseSystemPasswordChar = true;
            Label con = new Label(); con.Left = 14; con.Top = 86; con.Width = 392; con.Height = 18; con.ForeColor = Color.DimGray;
            Button ok = new Button(); ok.Text = "OK"; ok.Left = 232; ok.Top = 112; ok.Width = 84; ok.DialogResult = DialogResult.OK;
            Button hu = new Button(); hu.Text = "Hủy"; hu.Left = 322; hu.Top = 112; hu.Width = 84; hu.DialogResult = DialogResult.Cancel;
            f.Controls.Add(l); f.Controls.Add(t); f.Controls.Add(con); f.Controls.Add(ok); f.Controls.Add(hu); f.AcceptButton = ok; f.CancelButton = hu; f.ActiveControl = t;
            DateTime het = DateTime.UtcNow.AddSeconds(gioiHanGiay);
            System.Windows.Forms.Timer tm = new System.Windows.Forms.Timer(); tm.Interval = 700;
            tm.Tick += delegate
            {
                int con_ = (int)(het - DateTime.UtcNow).TotalSeconds;
                if (con_ <= 0) { f.DialogResult = DialogResult.Cancel; return; }
                con.Text = "Tự hủy sau " + con_ + " giây nếu không nhập.";
                LenTren(f); t.Focus();
            };
            f.Shown += delegate { LenTren(f); t.Focus(); tm.Start(); };
            DialogResult kq = f.ShowDialog(); tm.Stop();
            return kq == DialogResult.OK ? t.Text : null;
        }
    }

    // 0 = hop le (hoac khong dat passkey); 1 = sai / huy; 2 = thieu passkey o che do im lang. Dung boi MSI (cai va go).
    static int CheckPasskey(string fileHash, string pw, string ui)
    {
        if (fileHash == "-") fileHash = "";
        string need = LocalPk(); if (need == "") need = fileHash;
        if (need == "") { MsiLog("khong dat passkey"); return 0; }
        int uil = 0; int.TryParse(ui, out uil);
        if (pw == "" && uil >= 3 && Environment.UserInteractive)
        {
            for (int i = 0; i < 3; i++)
            {
                string v = Prompt("Console System Agent", i == 0 ? "Nhập passkey để tiếp tục:" : "Passkey sai. Nhập lại (" + (3 - i) + " lần còn lại):", 180);
                if (v == null) { MsiLog("nguoi dung huy nhap passkey"); return 1; }
                if (PkOk(need, v)) { MsiLog("passkey dung"); return 0; }
            }
            MsiLog("passkey sai 3 lan"); return 1;
        }
        if (pw == "") { MsiLog("thieu PASSKEY (che do im lang): can them PASSKEY=... vao lenh msiexec"); return 2; }
        if (PkOk(need, pw)) { MsiLog("passkey dung"); return 0; }
        MsiLog("passkey sai"); return 1;
    }

    // ------------------------------------------------------------ go cai dat
    static void RunHidden(string exe, string args, int waitMs)
    {
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo(exe, args); psi.UseShellExecute = false; psi.CreateNoWindow = true;
            using (Process p = Process.Start(psi)) p.WaitForExit(waitMs);
        }
        catch { }
    }

    // Go dich vu, tac vu, khoa rieng, du lieu. KHONG xoa thu muc chuong trinh (MSI hoac lenh goi tu xoa sau khi tien trinh nay thoat).
    static void Teardown()
    {
        string sys = Environment.SystemDirectory;
        RunHidden(Path.Combine(sys, "schtasks.exe"), "/Delete /TN ConsoleSystemUserHelper /F", 15000);
        RunHidden(Path.Combine(sys, "schtasks.exe"), "/Delete /TN ConsoleSystemTray /F", 15000);
        try { using (ServiceController sc = new ServiceController("ConsoleSystemAgent")) { if (sc.Status != ServiceControllerStatus.Stopped) { sc.Stop(); sc.WaitForStatus(ServiceControllerStatus.Stopped, TimeSpan.FromSeconds(25)); } } } catch { }
        int me = Process.GetCurrentProcess().Id;
        foreach (Process p in Process.GetProcessesByName("cs-agent")) { try { if (p.Id != me) { p.Kill(); p.WaitForExit(5000); } } catch { } }
        RunHidden(Path.Combine(sys, "sc.exe"), "delete ConsoleSystemAgent", 15000);
        if (WuKhoiPhuc()) { try { Registry.LocalMachine.DeleteSubKeyTree(WuKhoa); } catch { } }     // dich vu da dung: khong ai dat lai
        WuDonKhoaRong(@"SOFTWARE\ConsoleSystem");
        try
        {
            string pfx = Path.Combine(Data, "client.pfx"); Dictionary<string, object> cf = LoadJson(Path.Combine(Data, "config.json"));
            if (File.Exists(pfx) && cf != null)
            {
                X509Certificate2 c = new X509Certificate2(File.ReadAllBytes(pfx), S(cf, "pfx_pass"), X509KeyStorageFlags.MachineKeySet);
                RSACryptoServiceProvider k = c.PrivateKey as RSACryptoServiceProvider;
                if (k != null) { k.PersistKeyInCsp = false; k.Clear(); }
            }
        }
        catch { }
        for (int i = 0; i < 5; i++) { try { if (Directory.Exists(Data)) Directory.Delete(Data, true); break; } catch { Thread.Sleep(1000); } }
        MsiLog("da go agent (teardown)");
    }

    static bool MsiInstalled()
    {
        foreach (string k in new string[] { "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\", "SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" })
        { using (RegistryKey r = Registry.LocalMachine.OpenSubKey(k + ProductCode)) { if (r != null) return true; } }
        return false;
    }

    // uninstall.bat -> cs-agent.exe --uninstall: yeu cau Administrator + passkey, roi go.
    static int DoUninstall(string progDir)
    {
        Application.EnableVisualStyles();
        if (!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
        { MessageBox.Show("Cần chạy bằng quyền Administrator (chuột phải uninstall.bat, Run as administrator).", "Console System Agent", MessageBoxButtons.OK, MessageBoxIcon.Warning); return 1; }
        string me = Process.GetCurrentProcess().MainModule.FileName;
        if (Path.GetFileName(me).Equals("cs-agent.exe", StringComparison.OrdinalIgnoreCase))
        {   // chay ban sao trong Temp: de MSI/lenh go xoa duoc cs-agent.exe va hop thoai ket qua van con sau khi go
            string tmp = Path.Combine(Path.GetTempPath(), "cs-uninstall-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".exe");
            File.Copy(me, tmp, true);
            ProcessStartInfo ps = new ProcessStartInfo(tmp, "--uninstall \"" + Path.GetDirectoryName(me) + "\""); ps.UseShellExecute = false;
            Process.Start(ps);
            return 0;
        }
        string pk = LocalPk(), pw = "";
        if (pk != "")
        {
            bool ok = false;
            for (int i = 0; i < 3 && !ok; i++)
            {
                string v = Prompt("Gỡ Console System Agent", i == 0 ? "Nhập passkey để gỡ agent:" : "Passkey sai. Nhập lại (" + (3 - i) + " lần còn lại):", 180);
                if (v == null) return 1;
                if (PkOk(pk, v)) { ok = true; pw = v; }
            }
            if (!ok) { MessageBox.Show("Passkey sai. Không gỡ.", "Console System Agent", MessageBoxButtons.OK, MessageBoxIcon.Error); return 1; }
        }
        else if (MessageBox.Show("Gỡ Console System Agent khỏi máy này?", "Console System Agent", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 1;
        string prog = progDir;
        if (MsiInstalled())
        {
            ProcessStartInfo psi = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "msiexec.exe"), "/x " + ProductCode + " /qn /norestart PASSKEY=\"" + pw.Replace("\"", "") + "\"");
            psi.UseShellExecute = false; psi.CreateNoWindow = true;
            int code = 1; using (Process p = Process.Start(psi)) { p.WaitForExit(180000); code = p.ExitCode; }
            if (code != 0 && code != 3010) { MessageBox.Show("Không gỡ được (msiexec mã " + code + "). Xem C:\\Windows\\Temp\\cs-agent-msi.log", "Console System Agent", MessageBoxButtons.OK, MessageBoxIcon.Error); return 1; }
        }
        else
        {
            Teardown();
            Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"), "/c ping -n 4 127.0.0.1 >nul & rmdir /s /q \"" + prog + "\"") { UseShellExecute = false, CreateNoWindow = true });
        }
        try { Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"), "/c ping -n 6 127.0.0.1 >nul & del /f /q \"" + me + "\"") { UseShellExecute = false, CreateNoWindow = true }); } catch { }
        MessageBox.Show("Đã gỡ Console System Agent.", "Console System Agent", MessageBoxButtons.OK, MessageBoxIcon.Information);
        return 0;
    }

    // ------------------------------------------------------------ bieu tuong khay he thong (chay trong phien nguoi dung: cs-agent.exe --tray)
    static Icon MakeIcon(Color c)
    {
        using (Bitmap b = new Bitmap(32, 32))
        {
            using (Graphics g = Graphics.FromImage(b))
            {
                g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias; g.Clear(Color.Transparent);
                using (Brush br = new SolidBrush(c)) g.FillEllipse(br, 1, 1, 30, 30);
                using (Font f = new Font("Segoe UI", 18, FontStyle.Bold, GraphicsUnit.Pixel))
                { StringFormat sf = new StringFormat(); sf.Alignment = StringAlignment.Center; sf.LineAlignment = StringAlignment.Center; g.DrawString("C", f, Brushes.White, new RectangleF(0, 1, 32, 32), sf); }
            }
            return (Icon)Icon.FromHandle(b.GetHicon()).Clone();
        }
    }

    static Dictionary<string, object> ReadStatus()
    {
        try
        {
            string f = Path.Combine(PubDir, "status.json");
            if (!File.Exists(f) || (DateTime.UtcNow - File.GetLastWriteTimeUtc(f)).TotalSeconds > 45) return null;
            return (Dictionary<string, object>)Js.DeserializeObject(File.ReadAllText(f, Encoding.UTF8));
        }
        catch { return null; }
    }

    static string StatusText(Dictionary<string, object> st)
    {
        if (st == null) return "Dịch vụ agent không chạy";
        if (S(st, "ket_noi") == "True")
        {
            long t; long.TryParse(S(st, "luc_ok"), out t);
            return "Đã kết nối server (nhịp " + new DateTime(1970, 1, 1).AddSeconds(t).ToLocalTime().ToString("HH:mm:ss") + ")";
        }
        return "Mất kết nối server" + (S(st, "loi") != "" ? ": " + S(st, "loi") : "");
    }

    static Form DiagForm;
    static void ShowDiag()
    {
        if (DiagForm != null && !DiagForm.IsDisposed) { DiagForm.Activate(); return; }
        Form f = new Form(); DiagForm = f;
        f.Text = "Console System Agent - chẩn đoán kết nối"; f.Width = 1040; f.Height = 560; f.StartPosition = FormStartPosition.CenterScreen;
        Label tt = new Label(); tt.Dock = DockStyle.Top; tt.Height = 34; tt.Padding = new Padding(8, 8, 0, 0); tt.Font = new Font("Segoe UI", 10, FontStyle.Bold); tt.Text = "Đang kiểm tra...";
        ListView lv = new ListView(); lv.Dock = DockStyle.Fill; lv.View = View.Details; lv.FullRowSelect = true; lv.GridLines = true; lv.Font = new Font("Segoe UI", 9);
        lv.Columns.Add("Kết quả", 80); lv.Columns.Add("Mục kiểm tra", 440); lv.Columns.Add("Chi tiết", 500); lv.ShowItemToolTips = true;
        Panel pn = new Panel(); pn.Dock = DockStyle.Bottom; pn.Height = 44;
        Button qb = new Button(); qb.Text = "Quét lại"; qb.Left = 8; qb.Top = 8; qb.Width = 110;
        Button cb = new Button(); cb.Text = "Chép kết quả"; cb.Left = 128; cb.Top = 8; cb.Width = 120;
        pn.Controls.Add(qb); pn.Controls.Add(cb);
        f.Controls.Add(lv); f.Controls.Add(pn); f.Controls.Add(tt);
        long[] req = new long[] { 0 };
        System.Windows.Forms.Timer t = new System.Windows.Forms.Timer(); t.Interval = 800;
        Action chay = delegate()
        {
            try { req[0] = Now() - 1; File.WriteAllText(Path.Combine(NdDir, "diag.flag"), "1"); tt.Text = "Đang kiểm tra..."; tt.ForeColor = SystemColors.ControlText; qb.Enabled = false; lv.Items.Clear(); t.Start(); }
            catch (Exception ex) { tt.Text = "Không gửi được yêu cầu: " + ex.Message; }
        };
        t.Tick += delegate
        {
            try
            {
                string fp = Path.Combine(PubDir, "diag.json"); if (!File.Exists(fp)) return;
                Dictionary<string, object> d = (Dictionary<string, object>)Js.DeserializeObject(File.ReadAllText(fp, Encoding.UTF8));
                long bd; long.TryParse(S(d, "luc_bd"), out bd); if (bd < req[0]) return;
                lv.BeginUpdate(); lv.Items.Clear(); int loi = 0, cbao = 0;
                foreach (object o in L(d["muc"]))
                {
                    Dictionary<string, object> m = (Dictionary<string, object>)o; string k = S(m, "tt");
                    ListViewItem li = new ListViewItem(k == "ok" ? "Đạt" : (k == "canhbao" ? "Cảnh báo" : "Lỗi")); li.SubItems.Add(S(m, "ten")); li.SubItems.Add(S(m, "gc"));
                    li.ForeColor = k == "ok" ? Color.FromArgb(20, 130, 60) : (k == "canhbao" ? Color.FromArgb(190, 110, 0) : Color.FromArgb(200, 30, 30));
                    if (k == "loi") loi++; else if (k == "canhbao") cbao++;
                    lv.Items.Add(li);
                }
                lv.EndUpdate();
                if (S(d, "dang") == "False") { t.Stop(); qb.Enabled = true; tt.Text = loi > 0 ? "Có " + loi + " lỗi cần xử lý" : (cbao > 0 ? "Hoạt động, có " + cbao + " cảnh báo" : "Mọi mục đều đạt"); tt.ForeColor = loi > 0 ? Color.FromArgb(200, 30, 30) : Color.FromArgb(20, 130, 60); }
                else tt.Text = "Đang kiểm tra... (" + lv.Items.Count + " mục xong)";
            }
            catch { }
        };
        qb.Click += delegate { chay(); };
        cb.Click += delegate
        {
            StringBuilder sb = new StringBuilder(); sb.AppendLine("Console System Agent " + VER + " - " + Environment.MachineName + " - " + DateTime.Now.ToString("dd/MM/yyyy HH:mm:ss"));
            foreach (ListViewItem li in lv.Items) sb.AppendLine("[" + li.Text + "] " + li.SubItems[1].Text + ": " + li.SubItems[2].Text);
            try { Clipboard.SetText(sb.ToString()); tt.Text = "Đã chép kết quả vào clipboard."; } catch { }
        };
        f.FormClosed += delegate { t.Stop(); t.Dispose(); };
        f.Show(); f.Activate(); chay();
    }

    static Form LogForm;
    static void ShowLog()
    {
        if (LogForm != null && !LogForm.IsDisposed) { LogForm.Activate(); return; }
        Form f = new Form(); LogForm = f;
        f.Text = "Console System Agent - nhật ký"; f.Width = 920; f.Height = 560; f.StartPosition = FormStartPosition.CenterScreen;
        TextBox tb = new TextBox(); tb.Multiline = true; tb.ReadOnly = true; tb.Dock = DockStyle.Fill; tb.ScrollBars = ScrollBars.Both; tb.WordWrap = false;
        tb.Font = new Font("Consolas", 9); tb.BackColor = Color.White;
        f.Controls.Add(tb);
        string[] last = new string[] { null };
        System.Windows.Forms.Timer t = new System.Windows.Forms.Timer(); t.Interval = 1500;
        t.Tick += delegate(object o, EventArgs e)
        {
            try
            {
                string x = File.ReadAllText(Path.Combine(PubDir, "log.txt"), Encoding.UTF8);
                if (x != last[0]) { last[0] = x; tb.Text = x; tb.SelectionStart = tb.TextLength; tb.ScrollToCaret(); }
            }
            catch { }
        };
        t.Start(); f.FormClosed += delegate { t.Stop(); t.Dispose(); };
        f.Show(); f.Activate();
    }

    // Windows 11 mac dinh dua bieu tuong moi vao muc an (mui ten ^): dat IsPromoted de hien thang tren thanh tac vu (khong co thi bo qua).
    static void PromoteIcon()
    {
        try
        {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey("Control Panel\\NotifyIconSettings", true))
            {
                if (k == null) return;
                foreach (string n in k.GetSubKeyNames())
                    using (RegistryKey s = k.OpenSubKey(n, true))
                    {
                        string p = s.GetValue("ExecutablePath") as string;
                        if (p != null && p.EndsWith("cs-agent.exe", StringComparison.OrdinalIgnoreCase) && !object.Equals(s.GetValue("IsPromoted"), 1)) s.SetValue("IsPromoted", 1, RegistryValueKind.DWord);
                    }
            }
        }
        catch { }
    }

    // Tro ly phien nguoi dung (may in rieng, man hinh): chay powershell AN tu tien trinh khay (winexe, CreateNoWindow).
    // Truoc day la tac vu ConsoleSystemUserHelper goi thang powershell.exe -WindowStyle Hidden: Windows 11 mo bang
    // Windows Terminal nen van hien cua so moi lan dang nhap.
    static void StartUserHelper()
    {
        try
        {
            string f = Path.Combine(Data, "agent-user.ps1");
            if (!File.Exists(f)) return;
            ProcessStartInfo psi = new ProcessStartInfo(PsExe, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + f + "\"");
            psi.UseShellExecute = false; psi.CreateNoWindow = true;
            Process.Start(psi);
        }
        catch { }
    }

    static void RunTray()
    {
        bool moi; Mutex mx = new Mutex(true, "Local\\ConsoleSystemTray", out moi);
        if (!moi) return;
        StartUserHelper();
        Application.EnableVisualStyles();
        NotifyIcon ni = new NotifyIcon(); ni.Text = "Console System Agent"; ni.Visible = true;
        Icon xanh = MakeIcon(Color.FromArgb(34, 160, 90)), cam = MakeIcon(Color.FromArgb(230, 140, 30));
        ni.Icon = cam;
        ContextMenuStrip m = new ContextMenuStrip();
        ToolStripMenuItem h = new ToolStripMenuItem("Console System Agent " + VER); h.Enabled = false;
        ToolStripMenuItem st = new ToolStripMenuItem("Đang kiểm tra..."); st.Enabled = false;
        ToolStripMenuItem lg = new ToolStripMenuItem("Xem log");
        ToolStripMenuItem sy = new ToolStripMenuItem("Đồng bộ ngay (lấy policy và phần mềm từ server)");
        ToolStripMenuItem cd = new ToolStripMenuItem("Chẩn đoán kết nối...");
        m.Items.Add(h); m.Items.Add(st); m.Items.Add(new ToolStripSeparator()); m.Items.Add(lg); m.Items.Add(cd); m.Items.Add(sy);
        ni.ContextMenuStrip = m;
        lg.Click += delegate { ShowLog(); };
        cd.Click += delegate { ShowDiag(); };
        System.Windows.Forms.Timer kq = new System.Windows.Forms.Timer(); kq.Interval = 6000;
        kq.Tick += delegate
        {
            kq.Stop(); Dictionary<string, object> s2 = ReadStatus();
            ni.ShowBalloonTip(4000, "Console System Agent", s2 != null && S(s2, "ket_noi") == "True" ? "Đồng bộ xong. " + StatusText(s2) : StatusText(s2), s2 != null && S(s2, "ket_noi") == "True" ? ToolTipIcon.Info : ToolTipIcon.Warning);
        };
        sy.Click += delegate
        {
            try
            {
                File.WriteAllText(Path.Combine(NdDir, "sync.flag"), "1");
                ni.ShowBalloonTip(2500, "Console System Agent", "Đã gửi yêu cầu đồng bộ tới server...", ToolTipIcon.Info);
                kq.Stop(); kq.Start();
            }
            catch (Exception ex) { ni.ShowBalloonTip(4000, "Console System Agent", "Không gửi được yêu cầu: " + ex.Message, ToolTipIcon.Error); }
        };
        System.Windows.Forms.Timer tm = new System.Windows.Forms.Timer(); tm.Interval = 3000;
        int dem = 0;
        tm.Tick += delegate
        {
            if (dem++ < 3) PromoteIcon();
            WuKhay(ni);
            Dictionary<string, object> s2 = ReadStatus(); string tx = StatusText(s2);
            st.Text = tx; string tip = "Console System Agent - " + tx; ni.Text = tip.Length > 63 ? tip.Substring(0, 63) : tip;
            ni.Icon = s2 != null && S(s2, "ket_noi") == "True" ? xanh : cam;
        };
        tm.Start(); tm.Interval = 3000;
        Application.Run();
        ni.Visible = false; GC.KeepAlive(mx);
    }

    // ============================================================ CAP NHAT WINDOWS NGAY
    // Agent tu tri: giu lenh trong HKLM (nguoi dung thuong chi doc), hoi nguoi dung, cai bang WUA, bao ket qua bu.
    // Lenh tu Console CHI gom so va ma dot; script WUA va ma phan loai la hang. DICH VU KHONG BAO GIO KHOI DONG LAI MAY:
    // chi nguoi dung bam nut tren bang cua khay. Moi moc gio la UTC (giay), rieng gio nhac theo gio may.
    // CHUA KIEM tren Windows that: chinh sach AUOptions=2 co giu duoc Windows khong tu khoi dong lai hay khong.
    const string WuKhoa = @"SOFTWARE\ConsoleSystem\Wu";          // gia tri TrangThai (mot JSON), Khoa (tam khong ghi chinh sach)
    const string WuKhoaGoc = @"SOFTWARE\ConsoleSystem\WuGoc";    // gia tri truoc khi Console ghi + gia tri Console ghi
    const string WuPol = @"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate";
    const long WuTran = 4 * 3600;
    static readonly object WuLock = new object();
    static volatile bool WuDangChay;
    static string WuHopId = "", WuHopTraLoi = "", WuHopDaHien = "", WuPubCu = null;

    const string WuPs = @"$ErrorActionPreference = 'Stop'
$che = '__CHE__'
$kb = @()
$ma = @()
function Ra($kq) { 'CSWU KQ=' + $kq + ' KB=' + ($kb -join ',') + ' MA=' + ($ma -join ',') }
try {
    if ((New-Object -ComObject Microsoft.Update.SystemInfo).RebootRequired) { if ($che -eq 'cai') { Ra 'cho_truoc' } else { Ra 'cho_kd' }; return }
    $phien = New-Object -ComObject Microsoft.Update.Session
    if ($che -eq 'cai' -and $phien.CreateUpdateInstaller().IsBusy) { Ra 'ban'; return }
    $ds = $phien.CreateUpdateSearcher().Search(""IsInstalled=0 and IsHidden=0 and Type='Software' and BrowseOnly=0"").Updates
    $chon = New-Object -ComObject Microsoft.Update.UpdateColl
    foreach ($u in $ds) {
        if (@($u.Categories | Where-Object { $_.CategoryID -eq '0fa1201d-4330-4fa8-8ae9-b877473b6441' }).Count -eq 0) { continue }
        if ($u.InstallationBehavior.CanRequestUserInput) { continue }
        [void]$chon.Add($u)
        foreach ($k in $u.KBArticleIDs) { $kb += 'KB' + $k }
    }
    if ($chon.Count -eq 0) { if ($che -eq 'cai') { Ra 'khong_co' } else { Ra 'sach' }; return }
    if ($che -ne 'cai') { Ra 'con'; return }
    foreach ($u in $chon) { if (-not $u.EulaAccepted) { $u.AcceptEula() } }
    $tai = $phien.CreateUpdateDownloader()
    $tai.Updates = $chon
    $rt = $tai.Download().ResultCode
    if ($rt -ne 2 -and $rt -ne 3) { $ma += 'tai_' + $rt; Ra 'loi_tam'; return }
    $cd = $phien.CreateUpdateInstaller()
    $cd.Updates = $chon
    $r = $cd.Install()
    for ($i = 0; $i -lt $chon.Count; $i++) { $x = $r.GetUpdateResult($i); if ($x.ResultCode -ne 2) { $ma += ('0x{0:X8}' -f $x.HResult) } }
    if ($r.RebootRequired) { Ra 'cho_kd' } elseif ($r.ResultCode -eq 2) { Ra 'xong' } else { Ra 'loi' }
} catch {
    $ma += ('0x{0:X8}' -f $_.Exception.HResult)
    Ra 'loi_tam'
}
";

    // ------------------------------------------------------------ trang thai (ham thuan, chay thu duoc ngoai Windows)
    static long Lg(IDictionary d, string k) { long v; return long.TryParse(S(d, k), out v) ? v : 0; }
    static bool Co(IDictionary d, string k) { return S(d, k) == "True"; }
    static long Kep(IDictionary d, string k, long thap, long cao, long mac) { long v; if (!long.TryParse(S(d, k), out v)) return mac; return v < thap ? thap : (v > cao ? cao : v); }

    static Dictionary<string, object> WuDoc(string s)
    {
        if (string.IsNullOrEmpty(s)) return new Dictionary<string, object>();
        try { Dictionary<string, object> d = Js.DeserializeObject(s) as Dictionary<string, object>; if (d != null) return d; } catch { }
        Dictionary<string, object> h = new Dictionary<string, object>(); h["het_luot"] = true; return h;   // hong: KHONG bao gio la con du luot
    }

    static Dictionary<string, object> WuKep(Dictionary<string, object> job, long now)
    {
        string dot = S(job, "dot");
        if (!Regex.IsMatch(dot, @"^[0-9a-f]{1,32}\z")) return null;
        Dictionary<string, object> c = new Dictionary<string, object>();
        c["dot"] = dot;
        c["dem"] = Kep(job, "dem", 60, 3600, 600);
        c["hoan_phut"] = Kep(job, "hoan_phut", 1, 240, 240);
        c["hoan_toi_da"] = Kep(job, "hoan_toi_da", 0, 2, 0);
        c["gio_nhac"] = Kep(job, "gio_nhac", 0, 1439, 990);
        c["hen"] = Kep(job, "hen", 0, now + 30 * 86400, 0);
        c["het_han"] = Kep(job, "het_han", 0, now + 30 * 86400, now + 14 * 86400);
        return c;
    }

    static void WuBao(Dictionary<string, object> st, string tt, string loi, long now)
    {
        string dot = S(st, "dot");
        List<object> ds = new List<object>();
        foreach (object o in L(st.ContainsKey("kq") ? st["kq"] : null)) if (S(o as IDictionary, "dot") != dot) ds.Add(o);
        long luc = Math.Max(now, Lg(st, "luc_kq") + 1); st["luc_kq"] = luc;
        Dictionary<string, object> k = new Dictionary<string, object>();
        k["dot"] = dot; k["tt"] = tt; k["luc"] = luc; k["hoan"] = Math.Max(0, Lg(st, "hoan_toi_da") - Lg(st, "luot"));
        k["kb"] = st.ContainsKey("kb") ? L(st["kb"]) : new List<object>();
        k["loi"] = loi.Length > 200 ? loi.Substring(0, 200) : loi;
        ds.Add(k); while (ds.Count > 10) ds.RemoveAt(0);
        st["kq"] = ds;
    }

    static void WuSang(Dictionary<string, object> st, string tt, string loi, long now) { WuBoHoi(st); st["tt"] = tt; WuBao(st, tt, loi, now); }

    static void WuBoHoi(Dictionary<string, object> st) { st.Remove("hoi"); st.Remove("han_hoi"); st.Remove("hoi_luc"); st.Remove("ngan"); }

    static void WuAck(Dictionary<string, object> st, List<object> acks)
    {
        List<object> giu = new List<object>();
        foreach (object o in L(st.ContainsKey("kq") ? st["kq"] : null))
        {
            IDictionary k = o as IDictionary; bool xong = false;
            foreach (object a in acks) if (Convert.ToString(a) == S(k, "dot") + "|" + S(k, "luc")) xong = true;
            if (!xong) giu.Add(o);
        }
        st["kq"] = giu;
    }

    static bool WuDaBo(Dictionary<string, object> st, string dot)
    {
        foreach (object o in L(st.ContainsKey("bo") ? st["bo"] : null)) if (Convert.ToString(o) == dot) return true;
        return false;
    }

    static bool WuNhanDuoc(Dictionary<string, object> st, Dictionary<string, object> job)
    {
        string dot = S(job, "dot");
        return Regex.IsMatch(dot, @"^[0-9a-f]{1,32}\z") && S(st, "tt") != "dang_cai" && dot != S(st, "dot") && !WuDaBo(st, dot);
    }

    static bool WuNhanLenh(Dictionary<string, object> st, Dictionary<string, object> job, long now, string lyDo)
    {
        Dictionary<string, object> c = WuKep(job, now);
        if (c == null || S(st, "tt") == "dang_cai" || S(c, "dot") == S(st, "dot")) return false;
        WuBoHoi(st);
        foreach (string k in new string[] { "hoan_den", "dong_y", "thu_lai", "cai_tu", "cai_xong", "nhac_ngay", "kb", "bao_kd" }) st.Remove(k);
        foreach (KeyValuePair<string, object> kv in c) st[kv.Key] = kv.Value;
        st["luot"] = Co(st, "het_luot") ? 0 : Lg(c, "hoan_toi_da");
        st.Remove("het_luot");
        if (WuDaBo(st, S(c, "dot"))) { WuSang(st, "da_tra", "Đã trả Windows Update về như cũ, cần tạo đợt mới.", now); return true; }
        if (lyDo != "") { WuSang(st, "bo_qua", lyDo, now); return true; }
        st["luc_ok"] = now;
        WuSang(st, "da_hen", "", now);
        return true;
    }

    static void WuHuy(Dictionary<string, object> st, string dot, long now)
    {
        if (dot == "" || S(st, "dot") != dot || S(st, "tt") == "dang_cai") return;
        WuSang(st, "da_huy", "", now);
        st["dot"] = ""; st["tt"] = "";
    }

    static void WuBoLenh(Dictionary<string, object> st, string loi, long now)
    {
        string dot = S(st, "dot");
        if (dot == "" || WuDaBo(st, dot)) return;
        List<object> bo = L(st.ContainsKey("bo") ? st["bo"] : null); bo.Add(dot); while (bo.Count > 20) bo.RemoveAt(0);
        st["bo"] = bo;
        WuSang(st, "da_tra", loi, now);
    }

    static bool WuDangCai(Dictionary<string, object> st, long now) { return S(st, "tt") == "dang_cai" && now - Lg(st, "cai_tu") < WuTran; }

    static string WuDongY(Dictionary<string, object> st, long now)
    {
        st["dong_y"] = now; st["cai_tu"] = now;
        WuSang(st, "dang_cai", "", now);
        return "cai";
    }

    static void WuHoiMoi(Dictionary<string, object> st, long now, long giay, bool ngan)
    {
        st["hoi"] = Guid.NewGuid().ToString("N"); st["hoi_luc"] = now; st["han_hoi"] = now + giay; st["ngan"] = ngan;
    }

    // Buoc ke tiep. Tra ve viec dich vu phai lam: "" | "hoi" (bang hoi moi) | "cai" | "quet" | "nhac" (nhac khoi dong).
    static string WuBuoc(Dictionary<string, object> st, long now, long dvBatDau, bool coNguoi, string traLoi, bool choKd, long boot, bool dangChay)
    {
        string tt = S(st, "tt");
        if (S(st, "dot") == "") return "";
        if ((tt == "da_hen" || tt == "dang_hoi" || tt == "hoan" || tt == "thu_lai") && Lg(st, "het_han") < now) { WuSang(st, "het_han", "", now); return ""; }
        if (tt == "da_hen")
        {
            if (now < Lg(st, "hen") || now - dvBatDau < 300) return "";
            if (choKd)
            {
                if (!Co(st, "bao_kd")) { st["bao_kd"] = true; WuBao(st, "da_hen", "Máy đang chờ khởi động lại, khởi động xong mới cài.", now); }
                return "";
            }
            if (!coNguoi) return WuDongY(st, now);
            WuHoiMoi(st, now, Lg(st, "dem"), false);
            st["tt"] = "dang_hoi"; WuBao(st, "dang_hoi", "", now);
            return "hoi";
        }
        if (tt == "dang_hoi")
        {
            if (traLoi == "hoan" && Lg(st, "luot") > 0)
            {
                st["luot"] = Lg(st, "luot") - 1; st["hoan_den"] = now + Lg(st, "hoan_phut") * 60;
                string id = S(st, "hoi"); WuSang(st, "hoan", "", now); st["hoi"] = id;
                return "";
            }
            if (traLoi == "tiep" || !coNguoi) return WuDongY(st, now);
            if (now < Lg(st, "han_hoi")) return "";
            if (!Co(st, "ngan") && Lg(st, "han_hoi") < dvBatDau)
            {   // may tat qua han dem nguoc: bao ngan mot lan roi moi cai
                if (now - dvBatDau < 300) return "";
                WuHoiMoi(st, now, 120, true);
                return "hoi";
            }
            return WuDongY(st, now);
        }
        if (tt == "hoan")
        {
            if (now >= Lg(st, "hoan_den")) { st["tt"] = "da_hen"; WuBoHoi(st); }
            return "";
        }
        if (tt == "thu_lai")
        {
            if (now - Lg(st, "dong_y") > WuTran) { st["tt"] = "da_hen"; return ""; }
            if (now < Lg(st, "thu_lai") || choKd) return "";
            st["cai_tu"] = now;
            st["tt"] = "dang_cai"; WuBao(st, "dang_cai", "", now);
            return "cai";
        }
        if (tt == "dang_cai" || tt == "quet_lai")
        {   // dich vu khoi dong lai / qua tran giua chung: quet lai, khong chay mu
            if (dangChay) return "";
            if (Lg(st, "het_han") < now) { WuSang(st, "het_han", "", now); return ""; }
            if (tt == "quet_lai" && now < Lg(st, "thu_lai")) return "";
            st["tt"] = "quet_lai";
            return "quet";
        }
        if (tt == "cho_khoi_dong")
        {
            if (!choKd && boot > Lg(st, "cai_xong")) { WuSang(st, "xong", "", now); return ""; }
            DateTime gio = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(now).ToLocalTime();
            if (!coNguoi || gio.Hour * 60 + gio.Minute < Lg(st, "gio_nhac") || S(st, "nhac_ngay") == gio.ToString("yyyyMMdd")) return "";
            st["nhac_ngay"] = gio.ToString("yyyyMMdd");
            WuHoiMoi(st, now, 0, false);
            return "nhac";
        }
        return "";
    }

    static void WuKetQua(Dictionary<string, object> st, string ra, bool quet, long now)
    {
        Match m = Regex.Match(ra ?? "", @"(?m)^CSWU KQ=(\w+) KB=([0-9A-Za-z,]*) MA=([0-9A-Za-z_,]*)");
        string kq = m.Success ? m.Groups[1].Value : "loi_tam";
        string ma = m.Success ? m.Groups[3].Value : "khong nhan duoc ket qua";
        List<object> kb = new List<object>();
        foreach (string k in m.Groups[2].Value.Split(',')) if (k != "" && kb.Count < 30) kb.Add(k);
        if (kb.Count > 0) st["kb"] = kb;
        if (kq == "cho_kd") { st["cai_xong"] = now; st.Remove("nhac_ngay"); WuSang(st, "cho_khoi_dong", "", now); }
        else if (kq == "xong" || (quet && kq == "sach")) WuSang(st, "xong", "", now);
        else if (kq == "khong_co") WuSang(st, "khong_co_ban", "", now);
        else if (kq == "loi") WuSang(st, "loi", "Cài bản vá lỗi, mã " + ma, now);
        else if (quet && kq == "con") { st["tt"] = "da_hen"; WuBao(st, "da_hen", "", now); }
        else
        {   // WUA ban, dang cho khoi dong, mat mang: chua phai loi, thu lai sau mot gio
            st["thu_lai"] = now + 3600;
            st["tt"] = quet ? "quet_lai" : "thu_lai";
            WuBao(st, "da_hen", ma == "" ? "Chờ thử lại (" + kq + ")." : "Chờ thử lại, mã " + ma, now);
        }
    }

    static bool WuQua45(Dictionary<string, object> st, long now, long nguong)
    {
        if (Lg(st, "luc_ok") <= 0) { st["luc_ok"] = now; return false; }
        return now - Lg(st, "luc_ok") > (nguong > 0 ? nguong : 45L * 86400);
    }

    static bool LaHaBan(string ban) { try { return new Version(ban) < new Version(VER); } catch { return false; } }

    static string WuLocTraLoi(string noiDung, string id)
    {
        Match m = Regex.Match(noiDung ?? "", "^" + Regex.Escape(id) + @" (tiep|hoan)\z");
        return id != "" && m.Success ? m.Groups[1].Value : "";
    }

    // ------------------------------------------------------------ registry: trang thai va chinh sach
    static string WuDocChuoi(string khoa, string ten)
    {
        using (RegistryKey k = Registry.LocalMachine.OpenSubKey(khoa)) return k == null ? null : Convert.ToString(k.GetValue(ten));
    }

    static void WuGhiChuoi(string khoa, string ten, string v) { using (RegistryKey k = Registry.LocalMachine.CreateSubKey(khoa)) k.SetValue(ten, v); }

    static Dictionary<string, object> WuLay()
    {
        try { return WuDoc(WuDocChuoi(WuKhoa, "TrangThai")); }
        catch { Dictionary<string, object> h = new Dictionary<string, object>(); h["het_luot"] = true; return h; }
    }

    static void WuGhi(Dictionary<string, object> st) { WuGhiChuoi(WuKhoa, "TrangThai", Js.Serialize(st)); }

    static bool WuCoKhoa(string khoa) { using (RegistryKey k = Registry.LocalMachine.OpenSubKey(khoa)) return k != null; }

    static bool WuCoGoc() { return WuCoKhoa(WuKhoaGoc); }

    static void WuDonKhoaRong(string khoa)
    {
        try
        {
            using (RegistryKey k = Registry.LocalMachine.OpenSubKey(khoa)) if (k == null || k.ValueCount > 0 || k.SubKeyCount > 0) return;
            Registry.LocalMachine.DeleteSubKey(khoa, false);
        }
        catch { }
    }

    static void WuKhoaGhi(long now) { WuGhiChuoi(WuKhoa, "Khoa", (now + 600).ToString()); }

    // "" = khong co chinh sach cua nguoi khac. Chi tro may chu WSUS thi van lam. (Chinh sach tu Intune/MDM khong nam o day: chua ho tro.)
    static string WuChinhSachLa()
    {
        IDictionary ghi = null;
        try { ghi = WuDoc(WuDocChuoi(WuKhoaGoc, "Goc"))["ghi"] as IDictionary; } catch { }
        string[] wsus = new string[] { "", "WUServer", "WUStatusServer", "UseWUServer", "UpdateServiceUrlAlternate", "TargetGroup", "TargetGroupEnabled" };
        foreach (string duong in new string[] { WuPol, WuPol + @"\AU" })
            using (RegistryKey k = Registry.LocalMachine.OpenSubKey(duong))
            {
                if (k == null) continue;
                foreach (string n in k.GetValueNames())
                {
                    if (Array.IndexOf(wsus, n) >= 0) continue;
                    if (duong != WuPol && ghi != null && ghi.Contains(n) && S(ghi, n) == Convert.ToString(k.GetValue(n))) continue;
                    return "Windows Update đang do chính sách công ty quản (" + n + ").";
                }
            }
        return "";
    }

    static string WuDatChinhSach(long now)
    {
        try
        {
            long khoa; long.TryParse(WuDocChuoi(WuKhoa, "Khoa"), out khoa);
            if (khoa > now) return "Máy vừa trả Windows Update về như cũ; tạo lại đợt sau 10 phút.";
            string la = WuChinhSachLa();
            if (la != "") { WuKhoiPhuc(); return la; }     // bo qua may nay thi khong de no o che do "chi bao" cua Console
            Dictionary<string, object> ghi = new Dictionary<string, object>(); ghi["AUOptions"] = 2; ghi["NoAutoRebootWithLoggedOnUsers"] = 1;
            bool coPol = WuCoKhoa(WuPol), coAu = WuCoKhoa(WuPol + @"\AU");
            using (RegistryKey au = Registry.LocalMachine.CreateSubKey(WuPol + @"\AU"))
            {
                if (!WuCoGoc())
                {   // ghi gia tri goc TRUOC khi dung toi chinh sach; da co thi khong de len
                    Dictionary<string, object> goc = new Dictionary<string, object>();
                    foreach (string n in ghi.Keys) goc[n] = au.GetValue(n);
                    Dictionary<string, object> d = new Dictionary<string, object>(); d["goc"] = goc; d["ghi"] = ghi; d["tao_pol"] = !coPol; d["tao_au"] = !coAu;
                    WuGhiChuoi(WuKhoaGoc, "Goc", Js.Serialize(d));
                }
                foreach (KeyValuePair<string, object> kv in ghi) au.SetValue(kv.Key, (int)kv.Value, RegistryValueKind.DWord);
            }
            return "";
        }
        catch (Exception e) { return "Không đặt được chính sách Windows Update: " + e.Message; }
    }

    // MOT ham khoi phuc duy nhat: chi tra gia tri con dung cai Console da ghi.
    static bool WuKhoiPhuc()
    {
        try
        {
            if (!WuCoGoc()) return true;
            Dictionary<string, object> d = WuDoc(WuDocChuoi(WuKhoaGoc, "Goc"));
            IDictionary goc = d.ContainsKey("goc") ? d["goc"] as IDictionary : null, ghi = d.ContainsKey("ghi") ? d["ghi"] as IDictionary : null;
            using (RegistryKey au = Registry.LocalMachine.OpenSubKey(WuPol + @"\AU", true))
            {
                if (au != null)
                    foreach (string n in new string[] { "AUOptions", "NoAutoRebootWithLoggedOnUsers" })
                    {
                        object nay = au.GetValue(n);
                        string cua = ghi != null ? S(ghi, n) : (n == "AUOptions" ? "2" : "1");
                        if (nay == null || Convert.ToString(nay) != cua) continue;
                        if (goc == null || !goc.Contains(n) || goc[n] == null) au.DeleteValue(n, false);
                        else au.SetValue(n, Convert.ToInt32(goc[n]), RegistryValueKind.DWord);
                    }
            }
            if (Co(d, "tao_au")) WuDonKhoaRong(WuPol + @"\AU");          // khoa do Console tao va khong con gi trong do
            if (Co(d, "tao_pol")) WuDonKhoaRong(WuPol);
            Registry.LocalMachine.DeleteSubKeyTree(WuKhoaGoc);
            return true;
        }
        catch (Exception e) { MsiLog("khong tra duoc chinh sach Windows Update: " + e.Message); return false; }
    }

    // cs-agent.exe --wu-khoi-phuc (go agent tu Console): dich vu co the dang chay nen khoa viec ghi chinh sach 10 phut
    static int WuLenhKhoiPhuc()
    {
        try
        {
            WuKhoaGhi(Now());
            if (!WuKhoiPhuc()) return 1;
            Dictionary<string, object> st = WuLay();
            if (st.Count > 0) { WuBoLenh(st, "Đã trả Windows Update về như cũ.", Now()); WuGhi(st); }
            return 0;
        }
        catch (Exception e) { MsiLog("wu-khoi-phuc: " + e.Message); return 1; }
    }

    // Chay tu OnStart, doc lap voi Init (chung chi hong van chay): mat lien lac qua 45 ngay thi tra chinh sach.
    static void Wu45Loop()
    {
        long thu = 0; try { long.TryParse(WuDocChuoi(WuKhoa, "Thu45Giay"), out thu); } catch { }   // chi de thu nghiem, HKLM chi quan tri ghi
        long cho = thu > 0 ? thu : 3600;
        while (!Halt)
        {
            for (long i = 0; i < cho && !Halt; i++) Thread.Sleep(1000);
            if (Halt) return;
            try
            {
                lock (WuLock)
                {
                    if (!WuCoGoc()) continue;
                    Dictionary<string, object> st = WuLay();
                    string truoc = Js.Serialize(st);
                    if (WuQua45(st, Now(), thu) && WuKhoiPhuc()) { WuBoLenh(st, "Tự trả sau 45 ngày không liên lạc được Console.", Now()); MsiLog("da tra Windows Update ve nhu cu: qua lau khong lien lac duoc Console"); }
                    if (Js.Serialize(st) != truoc) WuGhi(st);
                }
            }
            catch (Exception e) { MsiLog("wu45: " + e.Message); }
        }
    }

    // ------------------------------------------------------------ dich vu: nhip, viec, vong chay
    static string WuHdh()
    {
        using (RegistryKey k = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion"))
        {
            string ed = k == null ? "" : Convert.ToString(k.GetValue("EditionID")), loai = k == null ? "" : Convert.ToString(k.GetValue("InstallationType"));
            if (loai.StartsWith("Server") || ed.StartsWith("Server")) return "Windows Server: bản này chưa hỗ trợ.";
            if (ed.StartsWith("Core")) return "Windows Home: không đặt được chính sách giữ máy không tự khởi động.";
        }
        return "";
    }

    static void WuViec(Dictionary<string, object> job)
    {
        lock (WuLock)
        {
            Dictionary<string, object> st = WuLay();
            string kieu = S(job, "kieu"), dot = S(job, "dot"); long now = Now();
            if (kieu == "wu_huy") WuHuy(st, dot, now);
            else if (kieu == "wu_khoi_phuc")
            {
                if (!Regex.IsMatch(dot, @"^[0-9a-f]{1,32}\z") || S(st, "tt") == "dang_cai") return;
                bool ok = WuKhoiPhuc();
                st["dot"] = dot; st.Remove("kb");
                WuSang(st, ok ? "da_tra" : "loi", ok ? "" : "Không trả được chính sách Windows Update.", now);
            }
            else WuNhanLenh(st, job, now, WuNhanDuoc(st, job) ? (WuHdh() != "" ? WuHdh() : WuDatChinhSach(now)) : "");
            WuGhi(st);
        }
    }

    static void WuVaoNhip(Dictionary<string, object> body)
    {
        try
        {
            lock (WuLock)
            {
                Dictionary<string, object> st = WuLay();
                Dictionary<string, object> giu = new Dictionary<string, object>(); giu["dot"] = S(st, "dot");
                body["wu"] = giu;
                body["kq_wu"] = L(st.ContainsKey("kq") ? st["kq"] : null);
                if (WuDangCai(st, Now())) body["dang_cai"] = true;
            }
        }
        catch (Exception e) { Log("wu nhip: " + e.Message); }
    }

    static void WuSauNhip(Dictionary<string, object> r)
    {
        try
        {
            lock (WuLock)
            {
                Dictionary<string, object> st = WuLay();
                if (st.Count == 0) return;
                bool doi = false;
                if (Now() - Lg(st, "luc_ok") > 600) { st["luc_ok"] = Now(); doi = true; }
                if (r.ContainsKey("ack_wu")) { WuAck(st, L(r["ack_wu"])); doi = true; }
                if (doi) WuGhi(st);
            }
        }
        catch (Exception e) { Log("wu ack: " + e.Message); }
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct WtsPhien { public int Id; [MarshalAs(UnmanagedType.LPWStr)] public string Ten; public int TrangThai; }
    [DllImport("wtsapi32.dll", EntryPoint = "WTSEnumerateSessionsW", CharSet = CharSet.Unicode)] static extern bool WTSEnumerateSessions(IntPtr h, int du, int ban, out IntPtr ds, out int so);
    [DllImport("wtsapi32.dll", EntryPoint = "WTSQuerySessionInformationW", CharSet = CharSet.Unicode)] static extern bool WTSQuerySessionInformation(IntPtr h, int phien, int loai, out IntPtr buf, out int dai);
    [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr p);
    [DllImport("kernel32.dll")] static extern ulong GetTickCount64();

    static List<int> WuPhienHoatDong()
    {   // moi phien dang hoat dong co nguoi dang nhap (ca RDP), khong chi phien console
        List<int> r = new List<int>(); IntPtr ds; int so;
        if (!WTSEnumerateSessions(IntPtr.Zero, 0, 1, out ds, out so)) return r;
        try
        {
            int co = Marshal.SizeOf(typeof(WtsPhien));
            for (int i = 0; i < so; i++)
            {
                WtsPhien p = (WtsPhien)Marshal.PtrToStructure(new IntPtr(ds.ToInt64() + i * co), typeof(WtsPhien));
                if (p.TrangThai != 0) continue;
                IntPtr buf; int dai;
                if (!WTSQuerySessionInformation(IntPtr.Zero, p.Id, 5, out buf, out dai)) continue;
                if (!string.IsNullOrEmpty(Marshal.PtrToStringUni(buf))) r.Add(p.Id);
                WTSFreeMemory(buf);
            }
        }
        finally { WTSFreeMemory(ds); }
        return r;
    }

    static bool WuChoKd()
    {
        foreach (string d in new string[] { @"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired", @"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending" })
            using (RegistryKey k = Registry.LocalMachine.OpenSubKey(d)) if (k != null) return true;
        return false;
    }

    // nd\ nguoi dung nao cung ghi duoc: chi doc tep nho, khong phai lien ket, dung ma lan hoi + tu khoa co dinh; khong ghi gi vao do.
    static List<string> WuTepTraLoi()
    {
        List<string> r = new List<string>();
        try
        {
            List<FileInfo> ds = new List<FileInfo>();
            foreach (string f in Directory.GetFiles(NdDir, "wu-*.ans")) if (!LaLienKet(f)) ds.Add(new FileInfo(f));
            ds.Sort(delegate(FileInfo a, FileInfo b) { return a.LastWriteTimeUtc.CompareTo(b.LastWriteTimeUtc); });
            foreach (FileInfo fi in ds) try { if (fi.Length < 100) r.Add(File.ReadAllText(fi.FullName, Encoding.ASCII)); } catch { }
        }
        catch { }
        return r;
    }

    static void WuXoaTraLoi()
    {
        try { foreach (string f in Directory.GetFiles(NdDir, "wu-*.ans")) try { XoaAnToan(NdDir, Path.GetFileName(f)); } catch { } } catch { }
    }

    static void WuChay(string dot, bool quet)
    {
        string o = "", e = ""; int c = 0;
        try { RunPs(WuPs.Replace("__CHE__", quet ? "quet" : "cai"), quet ? 1800 : (int)WuTran, out o, out e, out c); }
        catch (Exception ex) { e = ex.Message; }
        try
        {
            lock (WuLock)
            {
                Dictionary<string, object> st = WuLay();
                if (S(st, "dot") != dot || (S(st, "tt") != "dang_cai" && S(st, "tt") != "quet_lai")) return;
                if (c == -1 && !quet) { st["tt"] = "quet_lai"; st["thu_lai"] = 0; Log("cai ban va qua 4 gio, quet lai"); }
                else WuKetQua(st, o, quet, Now());
                WuGhi(st);
                Log("wu " + (quet ? "quet" : "cai") + ": " + S(st, "tt") + (e != "" ? " " + e : ""));
            }
        }
        catch (Exception ex) { Log("wu ket qua: " + ex.Message); }
        finally { WuDangChay = false; }
    }

    // Ngay truoc khi cai: dat lai lop giu (co the da bi xoa / bi chinh sach cong ty de len tu luc nhan lenh)
    static bool WuTruocKhiCai(Dictionary<string, object> st, long now)
    {
        string ly = WuDatChinhSach(now);
        if (ly == "") return true;
        WuSang(st, "bo_qua", ly, now);
        return false;
    }

    static void WuLoop()
    {
        long dv = (long)(Started - new DateTime(1970, 1, 1)).TotalSeconds;
        while (!Halt)
        {
            try
            {
                lock (WuLock)
                {
                    Dictionary<string, object> st = WuLay();
                    string truoc = Js.Serialize(st), dot = S(st, "dot");
                    if (dot != "")
                    {
                        string traLoi = "";
                        if (S(st, "tt") == "dang_hoi")
                        {
                            string id = S(st, "hoi");
                            foreach (string t in WuTepTraLoi()) { traLoi = WuLocTraLoi(t, id); if (traLoi != "") break; }
                            if (traLoi == "" && WuHopId == id) traLoi = WuHopTraLoi;
                        }
                        string lam = WuBuoc(st, Now(), dv, WuPhienHoatDong().Count > 0, traLoi, WuChoKd(), Now() - (long)(GetTickCount64() / 1000), WuDangChay);
                        if (lam == "hoi" || lam == "nhac") WuXoaTraLoi();
                        if (lam == "cai" || lam == "quet")
                        {
                            if (lam == "quet" || WuTruocKhiCai(st, Now()))
                            {
                                bool quet = lam == "quet"; WuDangChay = true;
                                Bg("wu-cai", delegate() { WuChay(dot, quet); });
                            }
                        }
                    }
                    if (Js.Serialize(st) != truoc) WuGhi(st);
                    WuCongKhai(st);
                    WuHopDuPhong(st);
                }
            }
            catch (Exception e) { Log("wu loi: " + e.Message); }
            for (int i = 0; i < 3 && !Halt; i++) Thread.Sleep(1000);
        }
    }

    // pub\wu.json: dieu khay can biet de ve bang hoi (nguoi dung chi doc)
    static void WuCongKhai(Dictionary<string, object> st)
    {
        string tt = S(st, "tt"), f = Path.Combine(PubDir, "wu.json");
        Dictionary<string, object> d = null;
        if (S(st, "hoi") != "" && (tt == "dang_hoi" || tt == "cho_khoi_dong" || tt == "hoan"))
        {
            d = new Dictionary<string, object>();
            d["id"] = S(st, "hoi"); d["loai"] = tt == "dang_hoi" ? "hoi" : (tt == "hoan" ? "da_hoan" : "kd");
            d["han"] = tt == "hoan" ? Lg(st, "hoan_den") : Lg(st, "han_hoi"); d["luot"] = Lg(st, "luot"); d["hoan_phut"] = Lg(st, "hoan_phut");
        }
        string moi = d == null ? "" : Js.Serialize(d);
        if (moi == WuPubCu) return;
        if (d == null) XoaAnToan(PubDir, "wu.json"); else SaveJson(f, d);
        WuPubCu = moi;
    }

    static string WuHoanChu(long phut) { return phut % 60 == 0 ? (phut / 60) + " giờ" : phut + " phút"; }

    // Co nguoi dang nhap ma khay khong phan hoi: hop thoai cua Windows o moi phien, cau tra loi dau tien thang.
    static void WuHopDuPhong(Dictionary<string, object> st)
    {
        string id = S(st, "hoi"), tt = S(st, "tt");
        if (id == "" || WuHopDaHien == id || (tt != "dang_hoi" && tt != "cho_khoi_dong")) return;
        long han = Lg(st, "han_hoi"), luc = Lg(st, "hoi_luc"), now = Now();
        if (now - luc < (han > luc ? Math.Min(120, (han - luc) / 2) : 120)) return;
        foreach (string t in WuTepTraLoi()) if (t.StartsWith(id + " ")) return;
        List<int> phien = WuPhienHoatDong();
        if (phien.Count == 0) return;
        WuHopDaHien = id;
        bool hoi = tt == "dang_hoi"; long luot = Lg(st, "luot");
        string tb = !hoi ? "Cần khởi động lại máy để hoàn tất cập nhật Windows. Hãy lưu việc đang làm rồi khởi động lại khi tiện."
            : (luot > 0 ? "Windows sắp cài bản vá bảo mật.\n\nCó: cài ngay.\nKhông: hoãn " + WuHoanChu(Lg(st, "hoan_phut")) + " (còn " + luot + " lần).\n\nKhông trả lời thì máy cài khi hết giờ."
                        : "Windows sắp cài bản vá bảo mật. Đã hết lượt hoãn.");
        int kieu = (hoi && luot > 0 ? 0x4 | 0x20 : 0x40) | 0x40000;
        int giay = hoi ? (int)Math.Max(10, han - now) : 3600;
        foreach (int p in phien)
        {
            int sid = p;
            Bg("wu-hop", delegate()
            {
                int resp; string tieu = "Console System";
                if (!WTSSendMessage(IntPtr.Zero, sid, tieu, tieu.Length * 2, tb, tb.Length * 2, kieu, giay, out resp, true) || !hoi) return;
                string tl = resp == 6 || resp == 1 ? "tiep" : (resp == 7 ? "hoan" : "");
                if (tl == "") return;
                lock (WuLock) { if (WuHopId != id) { WuHopId = id; WuHopTraLoi = tl; } }
            });
        }
    }

    // ------------------------------------------------------------ khay: bang hoi cua nguoi dung
    class WuForm : Form
    {   // luon tren cung nhung KHONG cuop con tro (dang go phim khong bam nham)
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x00000008; return p; } }
    }

    static Form WuBang;
    static string WuDaVe = "";

    static void WuKhayTraLoi(string id, string tu)
    {
        try { File.WriteAllText(Path.Combine(NdDir, "wu-" + Process.GetCurrentProcess().SessionId + ".ans"), id + " " + tu, Encoding.ASCII); } catch { }
    }

    static void WuDongBang()
    {
        if (WuBang != null && !WuBang.IsDisposed) WuBang.Close();
        WuBang = null;
    }

    static void WuKhoiDongLai()
    {   // chay bang quyen cua CHINH nguoi dung, khong ep dong ung dung con du lieu chua luu
        if (MessageBox.Show("Khởi động lại máy ngay bây giờ? Hãy lưu việc đang làm trước.", "Console System", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "shutdown.exe"), "/r /t 0"); psi.UseShellExecute = false; psi.CreateNoWindow = true;
            using (Process p = Process.Start(psi)) { if (p.WaitForExit(10000) && p.ExitCode != 0) MessageBox.Show("Không khởi động lại được. Hãy khởi động lại từ menu Start.", "Console System"); }
        }
        catch (Exception e) { MessageBox.Show("Không khởi động lại được: " + e.Message, "Console System"); }
    }

    static void WuKhay(NotifyIcon ni)
    {
        try
        {
            string f = Path.Combine(PubDir, "wu.json");
            Dictionary<string, object> d = File.Exists(f) ? LoadJson(f) : null;
            if (d == null) { WuDongBang(); return; }
            string id = S(d, "id"), loai = S(d, "loai");
            if (loai == "da_hoan")
            {   // chi bao "da hoan" khi dich vu xac nhan
                WuDongBang();
                if (WuDaVe != "h" + id) { WuDaVe = "h" + id; ni.ShowBalloonTip(5000, "Console System", "Đã hoãn cập nhật tới " + new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(Lg(d, "han")).ToLocalTime().ToString("HH:mm dd/MM") + ".", ToolTipIcon.Info); }
                return;
            }
            if (loai == "hoi" && Lg(d, "han") < Now()) { WuDongBang(); return; }
            if (WuDaVe == id) return;
            WuDongBang(); WuDaVe = id;
            WuBang = WuMoBang(d);
            WuKhayTraLoi(id, "thay");
        }
        catch { }
    }

    static Form WuMoBang(Dictionary<string, object> d)
    {
        string id = S(d, "id"); bool hoi = S(d, "loai") == "hoi"; long han = Lg(d, "han"), luot = Lg(d, "luot");
        WuForm f = new WuForm();
        f.Text = "Console System"; f.FormBorderStyle = FormBorderStyle.FixedDialog; f.MaximizeBox = false; f.MinimizeBox = false; f.ClientSize = new Size(430, 140);
        Rectangle v = Screen.PrimaryScreen.WorkingArea; f.StartPosition = FormStartPosition.Manual; f.Location = new Point(v.Right - f.Width - 12, v.Bottom - f.Height - 12);
        Label td = new Label(); td.Left = 14; td.Top = 14; td.Width = 402; td.Height = 24; td.Font = new Font("Segoe UI", 11, FontStyle.Bold); td.Text = hoi ? "Windows sắp cập nhật" : "Cần khởi động lại để hoàn tất";
        Label mt = new Label(); mt.Left = 14; mt.Top = 44; mt.Width = 402; mt.Height = 40; mt.Text = hoi ? "" : "Bản vá đã cài xong. Hãy lưu việc đang làm rồi khởi động lại khi tiện.";
        Button chinh = new Button(); chinh.Text = hoi ? "Tiếp tục" : "Khởi động lại ngay"; chinh.Left = 256; chinh.Top = 96; chinh.Width = 160; chinh.Height = 30;
        Button phu = new Button(); phu.Text = hoi ? "Hoãn " + WuHoanChu(Lg(d, "hoan_phut")) + " (còn " + luot + ")" : "Để sau"; phu.Left = 80; phu.Top = 96; phu.Width = 166; phu.Height = 30; phu.Visible = !hoi || luot > 0;
        f.Controls.Add(td); f.Controls.Add(mt); f.Controls.Add(chinh); f.Controls.Add(phu);
        chinh.Click += delegate { if (hoi) { WuKhayTraLoi(id, "tiep"); f.Close(); } else { f.Close(); WuKhoiDongLai(); } };
        phu.Click += delegate { if (hoi) WuKhayTraLoi(id, "hoan"); f.Close(); };
        System.Windows.Forms.Timer t = new System.Windows.Forms.Timer(); t.Interval = 1000;
        t.Tick += delegate
        {
            long con = Math.Max(0, han - Now());
            mt.Text = "Máy sẽ tải và cài bản vá bảo mật sau " + (con / 60) + ":" + (con % 60).ToString("00") + ". Agent không khởi động lại máy.";
            if (con == 0) f.Close();
        };
        f.FormClosed += delegate { t.Stop(); t.Dispose(); };
        if (hoi) t.Start();
        f.Show();
        return f;
    }

    // ------------------------------------------------------------ tu cap nhat
    static void SelfUpdate(Dictionary<string, object> up)
    {
        try
        {
            string cs = S(up, "cs"), ban = S(up, "ban");
            if (LaHaBan(ban)) lock (WuLock)
            {   // ban cu khong co ma khoi phuc: tra chinh sach va bo lenh cho truoc khi ha
                WuKhoiPhuc();
                Dictionary<string, object> st = WuLay();
                if (st.Count > 0) { WuBoLenh(st, "Agent hạ phiên bản, đã trả Windows Update về như cũ.", Now()); WuGhi(st); }
            }
            string dir = Path.Combine(Data, "tmp"); string src = Path.Combine(dir, "agent.new.cs"); string exe = Path.Combine(dir, "cs-agent.new.exe");
            File.WriteAllText(src, cs, new UTF8Encoding(true));
            string csc = Path.Combine(Environment.GetEnvironmentVariable("windir"), (Environment.Is64BitOperatingSystem ? "Microsoft.NET\\Framework64" : "Microsoft.NET\\Framework") + "\\v4.0.30319\\csc.exe");
            ProcessStartInfo psi = new ProcessStartInfo(csc, "/nologo /target:winexe /codepage:65001 /optimize+ /out:\"" + exe + "\" /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll \"" + src + "\"");
            psi.UseShellExecute = false; psi.CreateNoWindow = true; psi.RedirectStandardOutput = true;
            string kq; using (Process p = Process.Start(psi)) { kq = p.StandardOutput.ReadToEnd(); p.WaitForExit(120000); if (p.ExitCode != 0) { Log("bien dich ban moi that bai: " + kq); Thread.Sleep(60000); return; } }
            string cur = Process.GetCurrentProcess().MainModule.FileName;
            string ps1 = Path.Combine(dir, "update.ps1");
            File.WriteAllText(ps1, "Start-Sleep 2; Stop-Service ConsoleSystemAgent -Force; Get-Process cs-agent -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2; Copy-Item -LiteralPath '" + exe + "' -Destination '" + cur + "' -Force; Remove-Item -LiteralPath '" + exe + "','" + src + "' -Force -ErrorAction SilentlyContinue; Start-Service ConsoleSystemAgent; Start-ScheduledTask -TaskName ConsoleSystemTray -ErrorAction SilentlyContinue\r\n", new UTF8Encoding(true));
            Log("cap nhat len " + ban);
            Process.Start(new ProcessStartInfo(PsExe, "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + ps1 + "\"") { UseShellExecute = false, CreateNoWindow = true });
            Thread.Sleep(120000);
        }
        catch (Exception e) { Log("cap nhat loi: " + e.Message); Thread.Sleep(60000); }
    }
}
