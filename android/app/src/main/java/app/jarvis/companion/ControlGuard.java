package app.jarvis.companion;

/** Pure policy shared by Android execution and real JVM tests. */
public final class ControlGuard {
    private long generation, expires;
    public synchronized long start(long now) { generation++; expires=now+900000; return generation; }
    public synchronized void stop() { generation++; expires=0; }
    public synchronized boolean active(long epoch,long now) { return epoch==generation && expires>now; }
    public synchronized long remaining(long now) { return Math.max(0,expires-now); }
    public synchronized boolean expired(long now) { return expires>0 && expires<=now; }
    public static boolean allowed(String action) { return "launch_app".equals(action)||"list_apps".equals(action)||"navigate_home".equals(action); }
    public static String normalized(String value) {
        return java.text.Normalizer.normalize(value,java.text.Normalizer.Form.NFKC).toLowerCase(java.util.Locale.ROOT).replaceAll("[^\\p{L}\\p{M}\\p{N}]","");
    }
    public static boolean protectedApp(String pkg,String label) {
        String p=pkg.toLowerCase(java.util.Locale.ROOT), n=normalized(label);
        return p.contains("permissioncontroller")||p.equals("com.android.systemui")||p.contains("authenticator")||p.contains("bitwarden")||p.contains("onepassword")||p.contains("lastpass")||p.contains("keepass")||p.contains("dashlane")||p.contains("protonpass")||p.equals("proton.android.pass")||p.contains("samsungpass")||p.contains("enpass")||n.contains("password")||n.contains("authenticator");
    }
}
