"""Real loopback TLS/JVM checks of Android's production pin/cache code.

Uses a generated isolated test identity, never the user's certificate/private key.
No Android OS, physical phone, or microphone claim.
"""

import ctypes
import hashlib
import os
import socket
import ssl
import subprocess
import sys
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    import ipaddress

    runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs"
    folder = runtime / ("pinned-transport-" + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    assert folder.resolve().is_relative_to(runtime.resolve())
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "JARVIS isolated transport test")])
    now = datetime.now(UTC)
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                   .public_key(key.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1))
                   .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("192.168.31.31"))]), critical=False)
                   .sign(key, hashes.SHA256()))
    cert_file, key_file = folder / "fixture.pem", folder / "fixture-private.pem"
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    fingerprint = hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).hexdigest()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert_file, key_file)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    listener.settimeout(.2)
    port = listener.getsockname()[1]
    stopped = threading.Event()
    failures: list[str] = []

    def serve() -> None:
        while not stopped.is_set():
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            try:
                connection.settimeout(3)
                with context.wrap_socket(connection, server_side=True) as secured:
                    secured.sendall(b"*")
            except ssl.SSLError:
                connection.close()  # Wrong pin/host are expected handshake failures.
            except OSError as error:
                failures.append(type(error).__name__)
                connection.close()

    worker = threading.Thread(target=serve, daemon=True)
    worker.start()
    runner = folder / "VerifyPinnedTransport.java"
    runner.write_text('''package app.jarvis.companion;
import javax.net.ssl.*;
public class VerifyPinnedTransport {
 static void connect(SSLSocketFactory factory,int port,boolean trusted) throws Exception {
  try(SSLSocket socket=(SSLSocket)factory.createSocket("127.0.0.1",port)){
   socket.setSoTimeout(3000);socket.startHandshake();
   if(!trusted)throw new AssertionError("Untrusted identity accepted");
   if(socket.getInputStream().read()!=42)throw new AssertionError("Missing TLS response");
  }catch(SSLException rejected){if(trusted)throw rejected;}
 }
 public static void main(String[] args) throws Exception {
  int port=Integer.parseInt(args[0]);String pin=args[1];
  TransportIdentityCache<SSLSocketFactory> cache=new TransportIdentityCache<>();
  SSLSocketFactory first=cache.get("192.168.31.31#"+pin,()->PinnedTls.factory("192.168.31.31",pin));
  if(first!=cache.get("192.168.31.31#"+pin,()->{throw new AssertionError("Factory recreated");}))throw new AssertionError("Cache mismatch");
  connect(first,port,true);connect(first,port,true);
  SSLSocketFactory wrongPin=cache.get("192.168.31.31#wrong",()->PinnedTls.factory("192.168.31.31","0".repeat(64)));
  connect(wrongPin,port,false);
  SSLSocketFactory wrongHost=cache.get("192.168.31.32#"+pin,()->PinnedTls.factory("192.168.31.32",pin));
  connect(wrongHost,port,false);
  System.out.println("PASS production Android TLS/cache: real repeated TLS handshakes; factory reuse; wrong pin and wrong host rejected");
 }
}''', encoding="utf-8")
    java = Path(os.environ.get("JAVA_HOME", r"C:\Program Files\Java\jdk-17")) / "bin"
    sources = ROOT / "android/app/src/main/java/app/jarvis/companion"

    def run(command: list[str], timeout: int) -> None:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                                timeout=timeout, check=False)
        print(result.stdout, end="", flush=True)
        result.check_returncode()

    try:
        run([str(java/"javac.exe"), "-encoding", "UTF-8", "-d", str(folder), str(sources/"PinnedTls.java"), str(sources/"TransportIdentityCache.java"), str(runner)], 30)
        run([str(java/"java.exe"), "-cp", str(folder), "app.jarvis.companion.VerifyPinnedTransport", str(port), fingerprint], 20)
        assert not failures, failures
        print("LIMIT isolated loopback TLS fixture; physical Wi-Fi acceptance remains required", flush=True)
    finally:
        stopped.set()
        listener.close()
        worker.join(4)
        assert not worker.is_alive()


if __name__ == "__main__":
    if sys.platform == "win32" and ctypes.windll.shell32.IsUserAnAdmin():
        sys.path.insert(0, str(ROOT))
        from backend.desktop.standard_user import launch_standard_user

        raise SystemExit(launch_standard_user(Path(sys.executable).with_name("pythonw.exe"), ["-u", str(Path(__file__).resolve())], ROOT, wait=True))
    main()
