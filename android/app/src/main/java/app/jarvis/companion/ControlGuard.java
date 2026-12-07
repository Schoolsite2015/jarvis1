package app.jarvis.companion;

/** Pure policy shared by Android execution and real JVM tests. */
public final class ControlGuard {
    private long generation, expires;
    public synchronized long start(long now) { generation++; expires=now+900000; return generation; }
    public synchronized void stop() { generation++; expires=0; }
    public synchronized boolean active(long epoch,long now) { return epoch==generation && expires>now; }
    public synchronized long remaining(long now) { return Math.max(0,expires-now); }
    public synchronized boolean expired(long now) { return expires>0 && expires<=now; }
    public synchronized boolean noticeReady(long epoch,long now,boolean allowed,boolean visible){return active(epoch,now)&&allowed&&visible;}
    public synchronized boolean responseCurrent(long epoch,long now,String replySession,String currentSession){return replySession!=null&&!replySession.isEmpty()&&active(epoch,now)&&replySession.equals(currentSession);}
    public static String startProblem(boolean accessibility,boolean notifications,boolean unlocked,boolean paired){
        if(!accessibility)return "Enable JARVIS Accessibility in Android settings first";
        if(!notifications)return "Allow JARVIS control notifications in Notification settings";
        if(!unlocked)return "Unlock the phone before starting control";
        if(!paired)return "Pair with your desktop in JARVIS first";
        return null;
    }
    public static String[] supported(){return new String[]{"list_apps","launch_app","navigate_home","navigate_back"};}
    public static String[] supported(boolean screen){return screen?new String[]{"list_apps","launch_app","navigate_home","navigate_back","observe_screen","tap_element","scroll_ui","type_text","submit_search","navigate_recents"}:supported();}
    public static boolean allowed(String action) { for(String supported:supported(true))if(supported.equals(action))return true;return false; }
    public static boolean windowChanged(String beforePackage,int beforeWindow,String afterPackage,int afterWindow){
        return beforePackage!=null&&!beforePackage.isEmpty()&&afterPackage!=null&&!afterPackage.isEmpty()
            &&(!beforePackage.equals(afterPackage)||(beforeWindow>=0&&afterWindow>=0&&beforeWindow!=afterWindow));
    }
    public static String normalized(String value) {
        return java.text.Normalizer.normalize(value,java.text.Normalizer.Form.NFKC).toLowerCase(java.util.Locale.ROOT).replaceAll("[^\\p{L}\\p{M}\\p{N}]","");
    }
    public static boolean protectedApp(String pkg,String label) {
        String p=pkg.toLowerCase(java.util.Locale.ROOT), n=normalized(label);
        return p.contains("permissioncontroller")||p.equals("com.android.systemui")||p.contains("authenticator")||p.contains("bitwarden")||p.contains("onepassword")||p.contains("lastpass")||p.contains("keepass")||p.contains("dashlane")||p.contains("protonpass")||p.equals("proton.android.pass")||p.contains("samsungpass")||p.contains("enpass")||n.contains("password")||n.contains("authenticator");
    }
}
