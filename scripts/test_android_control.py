"""Real JVM checks of production phone policy; not Android OS or physical UI tests."""

import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    java = Path(os.environ.get("JAVA_HOME", r"C:\Program Files\Java\jdk-17")) / "bin"
    runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs"
    runtime.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phone-control-jvm-", dir=runtime) as name:
        folder = Path(name)
        runner = folder / "VerifyControl.java"
        runner.write_text('''import app.jarvis.companion.ControlGuard;
import app.jarvis.companion.ControlPresentation;
import app.jarvis.companion.TransportIdentityCache;
import app.jarvis.companion.UiSafety;
import app.jarvis.companion.UiEvidence;
import java.util.Arrays;
import java.util.HashSet;
public class VerifyControl {
 static int count=0;static void check(boolean value){count++;if(!value)throw new AssertionError("Check "+count);}
 public static void main(String[] args) throws Exception {
  ControlGuard guard=new ControlGuard();check(!guard.active(0,0));
  long first=guard.start(1000);check(guard.active(first,1000));check(guard.remaining(1000)==900000);
  check(guard.active(first,900999));check(!guard.active(first,901000));check(guard.expired(901000));
  long second=guard.start(2000);check(!guard.active(first,2000));check(guard.active(second,2000));
  guard.stop();check(!guard.active(second,2000));check(guard.remaining(2000)==0);check(!guard.expired(999999));
  check(!new ControlGuard().active(second,2000));
  for(String a:new String[]{"launch_app","list_apps","navigate_home","navigate_back"})check(ControlGuard.allowed(a));
  check(ControlGuard.supported().length==4);
  check(!ControlGuard.windowChanged("example.reader",5,"example.reader",5));
  check(ControlGuard.windowChanged("example.reader",5,"example.reader",6));
  check(ControlGuard.windowChanged("example.reader",5,"example.home",5));
  check(!ControlGuard.windowChanged("example.reader",-1,"example.reader",6));
  check(!ControlGuard.windowChanged("example.reader",5,"",6));
  check(!ControlGuard.windowChanged(null,5,"example.reader",6));
  for(String a:new String[]{"tap","send","call","delete","shell","open_url","grant_permission"})check(!ControlGuard.allowed(a));
  check(ControlGuard.supported(true).length==10);
  for(String a:new String[]{"observe_screen","tap_element","scroll_ui","type_text","submit_search","navigate_recents"})check(ControlGuard.allowed(a));
  check(ControlGuard.normalized("YouTube Music").equals("youtubemusic"));
  check(ControlGuard.normalized("ＹｏｕＴｕｂｅ").equals("youtube"));
  check(!ControlGuard.normalized("रामा").equals(ControlGuard.normalized("रीमा")));
  for(String p:new String[]{"com.android.permissioncontroller","com.android.systemui","com.x8bit.bitwarden","proton.android.pass","com.google.android.apps.authenticator2"})check(ControlGuard.protectedApp(p,"Control test"));
  check(ControlGuard.protectedApp("example.test","Password manager"));check(!ControlGuard.protectedApp("example.reader","Reader"));
  check(ControlGuard.startProblem(true,true,true,true)==null);
  check(ControlGuard.startProblem(false,true,true,true).contains("Accessibility"));
  check(ControlGuard.startProblem(true,false,true,true).contains("notifications"));
  check(ControlGuard.startProblem(true,true,false,true).contains("Unlock"));
  check(ControlGuard.startProblem(true,true,true,false).contains("Pair"));
  ControlGuard notifications=new ControlGuard();long epoch=notifications.start(1000);
  check(!notifications.noticeReady(epoch,1001,true,false));
  check(!notifications.noticeReady(epoch,1001,false,true));
  check(notifications.noticeReady(epoch,1001,true,true));
  notifications.stop();check(!notifications.noticeReady(epoch,1001,true,true));
  epoch=notifications.start(2000);check(!notifications.noticeReady(epoch,902000,true,true));
  check(notifications.responseCurrent(epoch,2001,"new","new"));
  check(!notifications.responseCurrent(epoch,2001,"old","new"));
  check(!notifications.responseCurrent(epoch,2001,null,null));
  check(!notifications.responseCurrent(epoch,2001,"",""));
  notifications.start(3000);check(!notifications.responseCurrent(epoch,3001,"new","new"));
  TransportIdentityCache<Object> cache=new TransportIdentityCache<>();int[] built={0};
  Object cached=cache.get("endpoint#pin-one",()->{built[0]++;return new Object();});
  check(cached==cache.get("endpoint#pin-one",()->{throw new AssertionError("Unnecessary TLS setup");}));
  Object replaced=cache.get("endpoint#pin-two",()->{built[0]++;return new Object();});
  check(cached!=replaced&&built[0]==2);
  try{cache.get("different-endpoint#pin-two",()->{throw new Exception("Unavailable");});check(false);}catch(Exception expected){check(true);}
  check(replaced==cache.get("endpoint#pin-two",()->{throw new AssertionError("Fallback changed identity");}));
  try{cache.get("",()->new Object());check(false);}catch(IllegalArgumentException expected){check(true);}
  try{cache.get("missing",()->null);check(false);}catch(IllegalStateException expected){check(true);}
  ControlPresentation page=new ControlPresentation("");page.failed("Control notifications are off");
  for(int tick=0;tick<10;tick++)check(page.render("Accessibility ready · control off").contains("Last start failed: Control notifications are off"));
  ControlPresentation recreated=new ControlPresentation(page.savedFailure());check(recreated.render("control off").contains("Control notifications are off"));
  recreated.starting();check(recreated.render("Control on").equals("Control on"));
  recreated.failed(null);check(!recreated.savedFailure().isEmpty());
  check(UiSafety.packageAllowed("com.android.chrome"));check(!UiSafety.packageAllowed("com.whatsapp"));
  check(UiSafety.safeQuery("JEE Advanced physics lectures"));check(UiSafety.safeQuery("भौतिकी के व्याख्यान"));
  for(String query:new String[]{"password secret","private@example.com","1234567890","https://example.com","hello\\nworld"})check(!UiSafety.safeQuery(query));
  check(UiSafety.resultsPage("com.android.chrome","google.com/search?q=physics"));
  check(!UiSafety.resultsPage("com.android.chrome","google.com.evil.test/search"));
  check(!UiSafety.resultsPage("com.android.chrome","evil.test/google.com"));
  check(UiSafety.purpose("com.android.settings","Display","","","TextView",false,true,false,false,false,false).equals("navigation"));
  check(UiSafety.purpose("com.android.settings","Dark theme","","","Switch",false,true,true,false,false,false).equals("read"));
  for(String label:new String[]{"Send","Buy","Delete","Subscribe","Like","Allow access","Sign in","Share"})check(UiSafety.purpose("com.google.android.youtube",label,"","video_title","Button",false,true,false,false,true,false).equals("read"));
  check(UiSafety.purpose("com.android.chrome","Physics lectures","","","link heading",false,true,false,false,false,true).equals("result"));
  check(UiSafety.purpose("com.android.chrome","Images","","","link",false,true,false,false,false,true).equals("read"));
  check(UiSafety.purpose("com.android.chrome","Physics lectures","","","link",false,true,false,false,false,false).equals("read"));
  check(UiSafety.actions("read",true).length==0);check(UiSafety.actions("input",false).length==1);check(UiSafety.actions("input",true).length==3);
  check(!UiEvidence.changed(new HashSet<>(Arrays.asList("Physics","00:01")),new HashSet<>(Arrays.asList("Physics","00:02")),1));
  check(!UiEvidence.changed(new HashSet<>(Arrays.asList("Display","Apps")),new HashSet<>(Arrays.asList("Display","Apps")),1));
  check(UiEvidence.changed(new HashSet<>(Arrays.asList("Apps","Display")),new HashSet<>(Arrays.asList("Display","Brightness","Dark theme")),3));
  check(UiEvidence.changed(new HashSet<>(Arrays.asList("2")),new HashSet<>(Arrays.asList("2+3")),1));
  check(UiSafety.purpose("com.google.android.calculator","C","Clear","id/clr","Button",false,true,false,false,false,false).equals("key"));
  check(UiSafety.purpose("com.google.android.calculator","2","","id/formula","TextView",true,true,false,false,false,false).equals("read"));
  check(UiSafety.purpose("com.google.android.calculator","More options","","","Button",false,true,false,false,false,false).equals("read"));
  System.out.println("PASS production ControlGuard: "+count+" real JVM checks; session expiry/generation/stop, finite actions, Unicode identity and protected apps");
 }
}''', encoding="utf-8")
        source = ROOT / "android/app/src/main/java/app/jarvis/companion/ControlGuard.java"
        presentation = source.with_name("ControlPresentation.java")
        cache = source.with_name("TransportIdentityCache.java")
        safety = source.with_name("UiSafety.java")
        evidence = source.with_name("UiEvidence.java")
        subprocess.run([str(java / "javac.exe"), "-encoding", "UTF-8", "-d", str(folder), str(source), str(presentation), str(cache), str(safety), str(evidence), str(runner)], check=True)
        subprocess.run([str(java / "java.exe"), "-cp", str(folder), "VerifyControl"], check=True)


if __name__ == "__main__":
    main()
