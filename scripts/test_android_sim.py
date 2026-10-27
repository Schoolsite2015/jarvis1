"""Real JVM tests of the production SIM confirmation broker; no calls or Android mocks."""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    java = Path(os.environ.get("JAVA_HOME", r"C:\Program Files\Java\jdk-17")) / "bin"
    evidence = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs"
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sim-jvm-", dir=evidence) as directory:
        runtime = Path(directory)
        runner = runtime / "VerifySim.java"
        runner.write_text('''import app.jarvis.companion.SimConfirmationBroker;
public class VerifySim {
 static int checks=0;
 static void check(boolean value){checks++;if(!value)throw new AssertionError("Check "+checks);}
 public static void main(String[] args){
  SimConfirmationBroker broker=new SimConfirmationBroker();
  String id=broker.preview("real-call-object-1","withheld","ANSWER",2,100);
  check(!broker.consumeOwnerConfirmation(id,"other-call","withheld","ANSWER",2,101));
  check(!broker.consumeOwnerConfirmation(id,"real-call-object-1","withheld","ANSWER",2,102));
  id=broker.preview("call-2","target-A","END",4,200);
  check(!broker.consumeOwnerConfirmation(id,"call-2","target-B","END",4,201));
  id=broker.preview("call-2","target-A","END",4,200);
  check(!broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",4,201));
  id=broker.preview("call-2","target-A","ANSWER",2,200);
  check(!broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",4,201));
  id=broker.preview("call-2","target-A","ANSWER",2,200);
  check(!broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",2,30200));
  id=broker.preview("call-2","target-A","ANSWER",2,200);
  broker.clear();check(!broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",2,201));
  id=broker.preview("call-2","target-A","ANSWER",2,200);
  broker.cancel(id);check(!broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",2,201));
  id=broker.preview("call-2","target-A","ANSWER",2,200);
  check(broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",2,201));
  check(!broker.consumeOwnerConfirmation(id,"call-2","target-A","ANSWER",2,202));
  for(int n=0;n<8;n++)broker.preview("call-"+n,"target","ANSWER",2,100);
  boolean bounded=false;try{broker.preview("extra","target","ANSWER",2,100);}catch(IllegalStateException e){bounded=true;}check(bounded);
  broker.preview("expired-slots","target","ANSWER",2,30100);check(true);
  check(SimConfirmationBroker.normalNumber("+91 98765-43210").equals("+919876543210"));
  check(SimConfirmationBroker.normalNumber("112").equals("112"));
  for(String bad:new String[]{"**21*1234567890#","*123#","tel:1234567","123;456","123@evil","１２３４５６７","12","+1234567890123456","123\\n456"}){
   boolean rejected=false;try{SimConfirmationBroker.normalNumber(bad);}catch(IllegalArgumentException e){rejected=true;}check(rejected);
  }
  SimConfirmationBroker.requireAiMode("OFF");check(true);
  for(String mode:new String[]{"AUTO","BUSY","MANUAL","unknown"}){boolean blocked=false;try{SimConfirmationBroker.requireAiMode(mode);}catch(IllegalStateException e){blocked=true;}check(blocked);}
  System.out.println("PASS actual production Java broker: "+checks+" checks; exact call/target/action/state, expiry, cancel, replay, bounds, MMI rejection and blocked AI modes");
 }
}''', encoding="utf-8")
        source = ROOT / "android/app/src/main/java/app/jarvis/companion/SimConfirmationBroker.java"
        subprocess.run([str(java / "javac.exe"), "-d", str(runtime), str(source), str(runner)], check=True)
        subprocess.run([str(java / "java.exe"), "-cp", str(runtime), "VerifySim"], check=True)


if __name__ == "__main__":
    main()
