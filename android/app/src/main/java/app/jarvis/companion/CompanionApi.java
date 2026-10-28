package app.jarvis.companion;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** Paired chat over pinned TLS on Wi-Fi, with the original loopback tunnel retained. */
final class CompanionApi {
    private volatile HttpURLConnection active;
    private volatile ConnectionProfile profile = ConnectionProfile.loopback();
    void configure(ConnectionProfile value) { profile=value; }
    JSONObject call(String method, String path, String token, JSONObject body) throws Exception {
        if (!(path.equals("enroll") || path.equals("status") || path.equals("chat") || path.equals("control/poll"))) throw new Exception("Unsupported companion request");
        ConnectionProfile selected=profile;
        HttpURLConnection connection = (HttpURLConnection) new URL(selected.base+"/companion/device/"+path).openConnection();
        if (connection instanceof javax.net.ssl.HttpsURLConnection) {
            ((javax.net.ssl.HttpsURLConnection)connection).setSSLSocketFactory(PinnedTls.factory(selected.host,selected.fingerprint));
        }
        active = connection;
        try {
            connection.setConnectTimeout(5000); connection.setReadTimeout(path.equals("control/poll")?5000:150000);
            connection.setInstanceFollowRedirects(false); connection.setRequestMethod(method);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            if (body != null) {
                connection.setRequestProperty("Content-Type", "application/json"); connection.setDoOutput(true);
                try (java.io.OutputStream output = connection.getOutputStream()) { output.write(body.toString().getBytes(StandardCharsets.UTF_8)); }
            }
            int status = connection.getResponseCode();
            InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
            String text;
            try (InputStream input = stream; java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream()) {
                if (input != null) { byte[] buffer=new byte[4096]; int size; while ((size=input.read(buffer))!=-1) { if(output.size()+size>131072) throw new Exception("Reply exceeds size limit"); output.write(buffer,0,size); } }
                text = output.size()==0 ? "{}" : output.toString(StandardCharsets.UTF_8.name());
            }
            JSONObject result = new JSONObject(text);
            if (status == 401) throw new Exception("Pairing expired or device revoked. Pair again on the desktop.");
            if (status < 200 || status >= 300) throw new Exception(result.optString("detail", "Request unavailable (" + status + ")"));
            return result;
        } finally { connection.disconnect(); if (active == connection) active = null; }
    }
    void cancel() { HttpURLConnection connection = active; if (connection != null) connection.disconnect(); }
}
