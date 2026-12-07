package app.jarvis.companion;

import java.io.InputStream;
import java.net.SocketTimeoutException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** Paired chat over pinned TLS on Wi-Fi, with the original loopback tunnel retained. */
final class CompanionApi {
    private volatile HttpURLConnection active;
    private volatile ConnectionProfile profile = ConnectionProfile.loopback();
    private final TransportIdentityCache<javax.net.ssl.SSLSocketFactory> tls = new TransportIdentityCache<>();
    void configure(ConnectionProfile value) { profile=value; }
    JSONObject call(String method, String path, String token, JSONObject body) throws Exception {
        if (!(path.equals("enroll") || path.equals("status") || path.equals("chat") || path.equals("control/poll"))) throw new Exception("Unsupported companion request");
        long started=System.nanoTime();String phase="preparing connection";
        ConnectionProfile selected=profile;
        HttpURLConnection connection = (HttpURLConnection) new URL(selected.base+"/companion/device/"+path).openConnection();
        if (connection instanceof javax.net.ssl.HttpsURLConnection) {
            ((javax.net.ssl.HttpsURLConnection)connection).setSSLSocketFactory(tls.get(selected.base+"#"+selected.fingerprint,()->PinnedTls.factory(selected.host,selected.fingerprint)));
        }
        active = connection;
        try {
            connection.setConnectTimeout(5000); connection.setReadTimeout(path.equals("control/poll")?5000:150000);
            connection.setInstanceFollowRedirects(false); connection.setRequestMethod(method);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            phase="connecting/TLS or sending request";
            if (body != null) {
                connection.setRequestProperty("Content-Type", "application/json"); connection.setDoOutput(true);
                try (java.io.OutputStream output = connection.getOutputStream()) { output.write(body.toString().getBytes(StandardCharsets.UTF_8)); }
            }
            phase="waiting for desktop reply";int status = connection.getResponseCode();
            phase="reading desktop reply";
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
        } catch(SocketTimeoutException error) {
            SocketTimeoutException detailed=new SocketTimeoutException("Wi-Fi timeout: "+phase+" after "+String.format(java.util.Locale.ROOT,"%.1f",(System.nanoTime()-started)/1e9)+"s");
            detailed.initCause(error);throw detailed;
        } finally { connection.disconnect(); if (active == connection) active = null; }
    }
    void cancel() { HttpURLConnection connection = active; if (connection != null) connection.disconnect(); }
}
