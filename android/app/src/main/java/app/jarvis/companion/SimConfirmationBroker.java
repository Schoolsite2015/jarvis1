package app.jarvis.companion;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/** Local owner confirmations, bound to one exact live call and state. No network entry point. */
public final class SimConfirmationBroker {
    private record Ticket(String call, String target, String action, int state, long until) {}
    private final Map<String, Ticket> pending = new HashMap<>();
    public synchronized String preview(String call, String target, String action, int state, long now) {
        pending.entrySet().removeIf(entry -> entry.getValue().until <= now);
        if (pending.size() >= 8) throw new IllegalStateException("Cancel existing call confirmations first");
        String id = UUID.randomUUID().toString();
        pending.put(id, new Ticket(call, target, action, state, now + 30_000));
        return id;
    }
    public synchronized boolean consumeOwnerConfirmation(String id, String call, String target, String action, int state, long now) {
        Ticket ticket = pending.remove(id);
        return ticket != null && ticket.until > now && ticket.call.equals(call)
            && ticket.target.equals(target) && ticket.action.equals(action) && ticket.state == state;
    }
    public synchronized void cancel(String id) { pending.remove(id); }
    public synchronized void clear() { pending.clear(); }
    public static String normalNumber(String input) {
        String number = input.trim().replace(" ", "").replace("-", "");
        if (!number.matches("\\+?[0-9]{3,15}"))
            throw new IllegalArgumentException("Use 3–15 digits with an optional leading +. MMI/USSD codes are not accepted.");
        return number;
    }
    public static void requireAiMode(String mode) {
        if (!mode.equals("OFF")) throw new IllegalStateException("AI answering blocked: no verified cellular audio capture/injection transport. No call will be auto-answered into silence. Carrier/provider routing needs separate setup and approval.");
    }
}
