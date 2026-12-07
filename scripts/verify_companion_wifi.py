"""Real TLS/SQLite/broker/local-model test using isolated runtimes and Java phone TLS code."""

import argparse
import functools
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def free_port(host):
    with socket.socket() as listener:
        listener.bind((host, 0))
        return listener.getsockname()[1]


def main():
    from backend.desktop.standard_user import is_administrator

    print("Verification worker administrator authority: " + str(is_administrator()), flush=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--hud", action="store_true")
    args = parser.parse_args()
    runtime = (
        Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("wifi-real-" + uuid.uuid4().hex)
    )
    runtime.mkdir(parents=True)
    backend_port, gateway_port = free_port("127.0.0.1"), free_port(args.host)
    root_token = secrets.token_urlsafe(40)
    environment = dict(
        os.environ,
        PYTHONPATH=str(ROOT),
        PYTHONUTF8="1",
        JARVIS_PORT=str(backend_port),
        JARVIS_SESSION_TOKEN=root_token,
        JARVIS_DATA_DIR=str(runtime / "data"),
        JARVIS_SECRETS_DIR=str(runtime / "secrets"),
    )
    environment.pop("JARVIS_TEST_MODE", None)
    processes = []
    logs = []

    def start(command, name):
        output = (runtime / name).open("wb")
        logs.append(output)
        process = subprocess.Popen(
            [sys.executable, "-u", *command],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        processes.append(process)
        return process

    def stop(process):
        if process.poll() is None:
            process.stdin.write(b"stop\n")
            process.stdin.flush()
            process.wait(timeout=20)
        assert process.returncode == 0, (
            f"Owned helper exited {process.returncode}; inspect private log"
        )

    try:
        backend = start(
            [str(ROOT / "scripts/verify_model_preferences.py"), "--serve"], "backend.log"
        )
        with httpx.Client(
            base_url=f"http://127.0.0.1:{backend_port}",
            headers={"Authorization": "Bearer " + root_token},
            trust_env=False,
            timeout=10,
        ) as desktop:
            for _ in range(150):
                try:
                    if desktop.get("/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if backend.poll() is not None:
                    raise RuntimeError("Isolated backend exited")
                time.sleep(0.1)
            else:
                raise RuntimeError("Backend readiness timed out")
            gateway = start(
                [
                    "-m",
                    "backend.companion_gateway",
                    "--host",
                    args.host,
                    "--port",
                    str(gateway_port),
                    "--backend-port",
                    str(backend_port),
                ],
                "gateway.log",
            )
            manifest = runtime / "secrets/companion-wifi/connection.json"
            for _ in range(150):
                if manifest.exists():
                    try:
                        info = json.loads(manifest.read_text())
                        with socket.create_connection((args.host, gateway_port), timeout=0.1):
                            break
                    except (OSError, ValueError):
                        pass
                if gateway.poll() is not None:
                    raise RuntimeError("TLS gateway exited")
                time.sleep(0.1)
            else:
                raise RuntimeError("TLS gateway readiness timed out")
            context = ssl.create_default_context(cafile=str(manifest.parent / "certificate.pem"))
            with httpx.Client(
                base_url=info["url"], verify=context, trust_env=False, timeout=150
            ) as phone:
                assert phone.get("/companion/device/status").status_code == 401
                assert (
                    phone.get(
                        "/companion/device/status",
                        headers={"Authorization": "Bearer " + root_token},
                    ).status_code
                    == 401
                )
                assert phone.post("/tools/execute", json={}).status_code == 404
                print(
                    "PASS real TLS on private IPv4; unauthenticated, desktop credential and desktop routes rejected",
                    flush=True,
                )

                def approved(path, body):
                    pending = desktop.post(path, json=body).json()
                    assert pending["requires_confirmation"]
                    assert (
                        desktop.post(
                            "/approvals/" + pending["approval_id"] + "/decision",
                            json={"decision": "approve"},
                        ).status_code
                        == 200
                    )
                    response = desktop.post(
                        path, json={**body, "approval_id": pending["approval_id"]}
                    )
                    assert response.status_code == 200, response.text
                    return response.json()

                pairing = approved("/companion/pairings", {"name": "Controlled Wi-Fi test"})
                enrolled = phone.post(
                    "/companion/device/enroll",
                    headers={"Authorization": "Bearer " + pairing["code"]},
                    json={},
                )
                assert enrolled.status_code == 200, enrolled.text
                device = enrolled.json()
                phone.headers["Authorization"] = "Bearer " + device["token"]
                assert (
                    phone.post(
                        "/companion/device/enroll",
                        headers={"Authorization": "Bearer " + pairing["code"]},
                        json={},
                    ).status_code
                    == 401
                )
                status = phone.get("/companion/device/status")
                assert status.status_code == 200, status.text
                assert status.json()["transport"] == "tls_wifi"
                print(
                    "PASS exact desktop approval, real one-use pairing, revocable scoped credential and authenticated status",
                    flush=True,
                )
                clock = phone.post("/companion/device/chat", json={"text": "What time is it?"})
                assert clock.status_code == 200 and clock.json()["source"] == "system_clock", (
                    clock.text
                )
                print("PASS real clock over TLS: " + clock.json()["text"], flush=True)
                started = time.perf_counter()
                ai = phone.post(
                    "/companion/device/chat", json={"text": "Explain RAM in one short sentence."}
                )
                assert ai.status_code == 200 and ai.json()["source"] == "local_model", ai.text
                print(
                    f"PASS real {ai.json()['model']} reply in {time.perf_counter() - started:.2f}s: {ai.json()['text']}",
                    flush=True,
                )
                source = runtime / "java/app/jarvis/companion"
                source.mkdir(parents=True)
                java = """package app.jarvis.companion;
import java.net.URL; import javax.net.ssl.HttpsURLConnection;
public class VerifyPinnedTls {
 public static void main(String[] args) throws Exception {
  String base=System.getenv("TEST_WIFI_URL"),pin=System.getenv("TEST_WIFI_PIN"),host=new URL(base).getHost();
  ConnectionProfile.parse(base+"#"+pin);
  for(String bad:new String[]{"http://192.168.31.31:8443#"+pin,"https://8.8.8.8:8443#"+pin,base+"/bad#"+pin,base+"#bad"}) {
   boolean rejected=false; try { ConnectionProfile.parse(bad); } catch(Exception e) { rejected=true; } if(!rejected) throw new Exception("Invalid profile accepted");
  }
  for(int test=0;test<3;test++) {
   HttpsURLConnection c=(HttpsURLConnection)new URL(base+"/companion/device/status").openConnection();
   c.setConnectTimeout(5000); c.setReadTimeout(10000); c.setSSLSocketFactory(PinnedTls.factory(test==2?"192.168.31.99":host,test==1?"0".repeat(64):pin));
   c.setRequestProperty("Authorization","Bearer "+System.getenv("TEST_WIFI_DEVICE"));
   boolean rejected=false; try { int code=c.getResponseCode(); if(test==0 && code!=200) throw new Exception("Authenticated Java request failed"); } catch(javax.net.ssl.SSLException e) { rejected=true; }
   finally { c.disconnect(); }
   if(test==0 && rejected || test>0 && !rejected) throw new Exception("TLS verification failed");
  }
  System.out.println("PASS actual Android Java TLS/profile code: trusted identity accepted; wrong pin and wrong IP SAN rejected");
 }
}"""
                verifier = source / "VerifyPinnedTls.java"
                verifier.write_text(java)
                java_home = Path(os.environ.get("JAVA_HOME", r"C:\Program Files\Java\jdk-17"))
                java_sources = ROOT / "android/app/src/main/java/app/jarvis/companion"
                subprocess.run(
                    [
                        str(java_home / "bin/javac.exe"),
                        "-d",
                        str(runtime / "java"),
                        str(verifier),
                        str(java_sources / "PinnedTls.java"),
                        str(java_sources / "ConnectionProfile.java"),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                java_env = dict(
                    os.environ,
                    TEST_WIFI_URL=info["url"],
                    TEST_WIFI_PIN=info["fingerprint"],
                    TEST_WIFI_DEVICE=device["token"],
                )
                java_result = subprocess.run(
                    [
                        str(java_home / "bin/java.exe"),
                        "-cp",
                        str(runtime / "java"),
                        "app.jarvis.companion.VerifyPinnedTls",
                    ],
                    env=java_env,
                    check=True,
                    timeout=45,
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                assert "PASS actual Android Java TLS/profile code" in java_result.stdout
                print(java_result.stdout.strip(), flush=True)
                original_identity = (manifest.parent / "certificate.pem").read_bytes()
                preference = approved("/companion/network/startup", {"enabled": True})
                assert preference["takes_effect"] == "next_desktop_launch"
                assert preference["start_with_jarvis"] is True
                assert (manifest.parent / "certificate.pem").read_bytes() == original_identity
                assert list(manifest.parent.glob("*.startup-backup.json"))
                print("PASS real broker-approved app startup preference: snapshot saved; identity unchanged", flush=True)
                stop(gateway)
                gateway = start(
                    [str(Path(__file__).resolve()), "--managed-worker"], "gateway-restart.log"
                )
                for _ in range(100):
                    try:
                        if phone.get("/companion/device/status").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Gateway restart failed")
                assert json.loads(manifest.read_text())["fingerprint"] == info["fingerprint"]
                print(
                    "PASS managed desktop gateway restart retains certificate and existing device pairing",
                    flush=True,
                )
                if args.hud:
                    from playwright.sync_api import expect, sync_playwright

                    from backend.desktop.runtime import AssetHandler, AssetServer

                    assets = AssetServer(
                        ("127.0.0.1", 0),
                        functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")),
                    )
                    threading.Thread(target=assets.serve_forever, daemon=True).start()
                    try:
                        with sync_playwright() as playwright:
                            browser = playwright.chromium.launch(headless=True)
                            try:
                                page = browser.new_page(
                                    viewport={"width": 1366, "height": 900}, reduced_motion="reduce"
                                )
                                errors = []
                                page.on("pageerror", lambda error: errors.append(str(error)))
                                page.add_init_script(
                                    "window.pywebview={api:{get_bootstrap:async()=>("
                                    + json.dumps(
                                        {
                                            "api_url": desktop.base_url.__str__().rstrip("/"),
                                            "session_token": root_token,
                                        }
                                    )
                                    + ")}};"
                                )
                                page.goto(
                                    f"http://127.0.0.1:{assets.server_port}/_launch/{assets.ui_capability}"
                                )
                                page.get_by_role("button", name="Settings", exact=True).click()
                                page.get_by_role(
                                    "button", name="Android Companion", exact=True
                                ).click()
                                expect(
                                    page.get_by_text("Encrypted gateway is listening", exact=False)
                                ).to_be_visible(timeout=10000)
                                expect(
                                    page.get_by_label("Secure Wi-Fi connection address")
                                ).to_have_value(info["url"] + "#" + info["fingerprint"])
                                startup = page.get_by_role("button", name="Review disable Wi-Fi startup", exact=True)
                                startup.click()
                                dialog = page.get_by_role("dialog", name="Confirm companion change")
                                expect(dialog).to_contain_text(info["fingerprint"])
                                expect(dialog).to_contain_text(info["url"])
                                dialog.get_by_role("button", name="Cancel", exact=True).click()
                                expect(dialog).not_to_be_visible()
                                assert json.loads(manifest.read_text())["start_with_jarvis"] is True
                                startup.click()
                                dialog.get_by_role("button", name="Confirm this change", exact=True).click()
                                expect(page.get_by_role("button", name="Review enable Wi-Fi startup", exact=True)).to_be_visible()
                                assert json.loads(manifest.read_text())["start_with_jarvis"] is False
                                assert phone.get("/companion/device/status").status_code == 200
                                page.get_by_role("button", name="Review enable Wi-Fi startup", exact=True).click()
                                dialog.get_by_role("button", name="Confirm this change", exact=True).click()
                                expect(startup).to_be_visible()
                                assert json.loads(manifest.read_text())["start_with_jarvis"] is True
                                assert (manifest.parent / "certificate.pem").read_bytes() == original_identity
                                print("PASS real HUD startup preview/cancel/disable/enable; live Wi-Fi stays connected and certificate is preserved", flush=True)
                                page.get_by_label(
                                    "Secure Wi-Fi connection address"
                                ).scroll_into_view_if_needed()
                                screenshot = (
                                    Path(os.environ["LOCALAPPDATA"])
                                    / "JARVIS/development-evidence/companion-wifi-startup.png"
                                )
                                screenshot.parent.mkdir(parents=True, exist_ok=True)
                                page.screenshot(path=str(screenshot), full_page=True)
                                assert not errors, errors
                                print(
                                    "PASS real production HUD displays independently verified TLS gateway state; zero page errors",
                                    flush=True,
                                )
                                print("Screenshot: " + str(screenshot), flush=True)
                            finally:
                                browser.close()
                    finally:
                        assets.shutdown()
                        assets.server_close()
                approved("/companion/revoke", {"device_id": device["device_id"]})
                assert phone.get("/companion/device/status").status_code == 401
                print("PASS durable desktop revocation immediately blocks Wi-Fi client", flush=True)
        print(
            "NOT TESTED: actual phone APK, router peer traffic, Windows inbound firewall",
            flush=True,
        )
        print("Private isolated runtime: " + str(runtime), flush=True)
    finally:
        for process in reversed(processes):
            stop(process)
        for log in logs:
            log.close()


if __name__ == "__main__":
    if "--managed-worker" in sys.argv:
        from backend.companion_gateway import DesktopWifiGateway

        managed = DesktopWifiGateway()
        try:
            managed.start(int(os.environ["JARVIS_PORT"]))
            for line in sys.stdin:
                if line.strip() == "stop":
                    break
        finally:
            managed.stop()
    else:
        main()
