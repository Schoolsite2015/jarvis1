package app.jarvis.companion;

import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Trust precisely the reviewed desktop identity, never a permissive trust-all manager. */
final class PinnedTls {
    static SSLSocketFactory factory(String host, String fingerprint) throws Exception {
        if (!fingerprint.matches("[a-fA-F0-9]{64}")) throw new CertificateException("Missing desktop certificate fingerprint");
        byte[] expected = new byte[32];
        for (int i=0; i<32; i++) expected[i]=(byte)Integer.parseInt(fingerprint.substring(i*2,i*2+2),16);
        X509TrustManager manager = new X509TrustManager() {
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            public void checkClientTrusted(X509Certificate[] chain, String auth) throws CertificateException { throw new CertificateException("Client certificates unsupported"); }
            public void checkServerTrusted(X509Certificate[] chain, String auth) throws CertificateException {
                try {
                    if (chain == null || chain.length != 1) throw new CertificateException("Unexpected desktop certificate chain");
                    X509Certificate certificate = chain[0]; certificate.checkValidity();
                    if (!MessageDigest.isEqual(expected, MessageDigest.getInstance("SHA-256").digest(certificate.getEncoded()))) throw new CertificateException("Desktop identity mismatch. Do not send credentials.");
                    boolean matches = false;
                    if (certificate.getSubjectAlternativeNames()!=null) for (java.util.List<?> alternative: certificate.getSubjectAlternativeNames()) {
                        if (Integer.valueOf(7).equals(alternative.get(0)) && host.equals(alternative.get(1))) matches = true;
                    }
                    if (!matches) throw new CertificateException("Desktop address does not match certificate");
                    certificate.verify(certificate.getPublicKey());
                } catch (CertificateException e) { throw e; }
                catch (Exception e) { throw new CertificateException("Desktop certificate rejected",e); }
            }
        };
        SSLContext context=SSLContext.getInstance("TLSv1.2");
        context.init(null,new TrustManager[]{manager},null);
        return context.getSocketFactory();
    }
}
