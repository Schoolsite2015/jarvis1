package app.jarvis.companion;

import java.net.URI;

/** A literal private IPv4 host and an out-of-band reviewed certificate fingerprint. */
final class ConnectionProfile {
    final String base, host, fingerprint;
    private ConnectionProfile(String base, String host, String fingerprint) { this.base=base; this.host=host; this.fingerprint=fingerprint; }
    static ConnectionProfile loopback() { return new ConnectionProfile("http://127.0.0.1:8000","127.0.0.1",""); }
    static ConnectionProfile parse(String value) throws Exception {
        URI uri = new URI(value.trim()); String host=uri.getHost(); String pin=uri.getFragment();
        if (!"https".equals(uri.getScheme()) || host==null || uri.getUserInfo()!=null || uri.getQuery()!=null || (uri.getRawPath()!=null && !uri.getRawPath().isEmpty()) || uri.getPort()<1024 || uri.getPort()>65535 || pin==null || !pin.matches("[a-fA-F0-9]{64}")) throw new Exception("Use the complete secure Wi-Fi connection address shown on your desktop.");
        String[] pieces=host.split("\\.");
        if (pieces.length!=4) throw new Exception("Private IPv4 address required");
        int[] n=new int[4];
        for(int i=0;i<4;i++) { if(!pieces[i].matches("0|[1-9][0-9]{0,2}")) throw new Exception("Invalid desktop address"); n[i]=Integer.parseInt(pieces[i]); if(n[i]>255) throw new Exception("Invalid desktop address"); }
        if(!(n[0]==10 || (n[0]==172 && n[1]>=16 && n[1]<=31) || (n[0]==192 && n[1]==168))) throw new Exception("Wi-Fi connection requires a private network address");
        return new ConnectionProfile("https://"+host+":"+uri.getPort(),host,pin.toLowerCase(java.util.Locale.ROOT));
    }
    String descriptor() { return fingerprint.isEmpty() ? "" : base+"#"+fingerprint; }
    String label() { return fingerprint.isEmpty() ? "USB / ADB" : "Encrypted Wi-Fi · "+host; }
}
