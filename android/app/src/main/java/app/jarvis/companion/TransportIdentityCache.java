package app.jarvis.companion;

/** One bounded, endpoint/pin-specific transport object; never stores credentials. */
public final class TransportIdentityCache<T> {
    public interface Factory<T>{T create() throws Exception;}
    private String identity="";
    private T value;
    public synchronized T get(String requested,Factory<T> factory) throws Exception {
        if(requested==null||requested.isEmpty())throw new IllegalArgumentException("Transport identity required");
        if(value!=null&&identity.equals(requested))return value;
        T candidate=factory.create();
        if(candidate==null)throw new IllegalStateException("Transport unavailable");
        identity=requested;value=candidate;return candidate;
    }
}
