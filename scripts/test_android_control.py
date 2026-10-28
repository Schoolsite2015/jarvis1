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
public class VerifyControl {
 static int count=0;static void check(boolean value){count++;if(!value)throw new AssertionError("Check "+count);}
 public static void main(String[] args){
  ControlGuard guard=new ControlGuard();check(!guard.active(0,0));
  long first=guard.start(1000);check(guard.active(first,1000));check(guard.remaining(1000)==900000);
  check(guard.active(first,900999));check(!guard.active(first,901000));check(guard.expired(901000));
  long second=guard.start(2000);check(!guard.active(first,2000));check(guard.active(second,2000));
  guard.stop();check(!guard.active(second,2000));check(guard.remaining(2000)==0);check(!guard.expired(999999));
  check(!new ControlGuard().active(second,2000));
  for(String a:new String[]{"launch_app","list_apps","navigate_home"})check(ControlGuard.allowed(a));
  for(String a:new String[]{"tap","type_text","send","call","delete","shell","open_url","grant_permission"})check(!ControlGuard.allowed(a));
  check(ControlGuard.normalized("YouTube Music").equals("youtubemusic"));
  check(ControlGuard.normalized("ＹｏｕＴｕｂｅ").equals("youtube"));
  check(!ControlGuard.normalized("रामा").equals(ControlGuard.normalized("रीमा")));
  for(String p:new String[]{"com.android.permissioncontroller","com.android.systemui","com.x8bit.bitwarden","proton.android.pass","com.google.android.apps.authenticator2"})check(ControlGuard.protectedApp(p,"Control test"));
  check(ControlGuard.protectedApp("example.test","Password manager"));check(!ControlGuard.protectedApp("example.reader","Reader"));
  System.out.println("PASS production ControlGuard: "+count+" real JVM checks; session expiry/generation/stop, finite actions, Unicode identity and protected apps");
 }
}''', encoding="utf-8")
        source = ROOT / "android/app/src/main/java/app/jarvis/companion/ControlGuard.java"
        subprocess.run([str(java / "javac.exe"), "-encoding", "UTF-8", "-d", str(folder), str(source), str(runner)], check=True)
        subprocess.run([str(java / "java.exe"), "-cp", str(folder), "VerifyControl"], check=True)


if __name__ == "__main__":
    main()
