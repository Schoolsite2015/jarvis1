package app.jarvis.companion;

import android.Manifest;
import android.app.*;
import android.content.Intent;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Handler;
import android.os.Looper;
import android.telecom.Call;
import android.telecom.CallAudioState;
import android.telecom.InCallService;
import android.telecom.TelecomManager;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.json.JSONObject;

/** Actual Telecom callbacks only. This service neither captures nor injects cellular audio. */
@SuppressWarnings("deprecation")
public final class SimCallService extends InCallService {
    static final Map<String, Call> calls = new LinkedHashMap<>();
    static final SimConfirmationBroker confirmations = new SimConfirmationBroker();
    static SimCallService active;
    static int revision;
    static String latestReceipt = "No SIM action dispatched.";
    private record Expected(String action, String target, long deadline) {}
    private static final Map<String, Expected> waiting = new LinkedHashMap<>();
    private final Map<Call, Call.Callback> callbacks = new LinkedHashMap<>();
    private static final String CHANNEL = "jarvis-sim-calls";
    private static final int NOTICE = 412;

    static String target(Call call) {
        Call.Details details = call.getDetails();
        if (details != null && details.getHandlePresentation() == TelecomManager.PRESENTATION_ALLOWED && details.getHandle() != null)
            return details.getHandle().getSchemeSpecificPart();
        return "Caller ID withheld or unavailable";
    }
    @Override public void onCallAdded(Call call) {
        super.onCallAdded(call); active = this;
        calls.put(UUID.randomUUID().toString(), call);
        Call.Callback callback = new Call.Callback() {
            @Override public void onStateChanged(Call changed, int state) { changed(); }
            @Override public void onDetailsChanged(Call changed, Call.Details details) { changed(); }
        };
        callbacks.put(call, callback); call.registerCallback(callback, new Handler(Looper.getMainLooper()));
        changed();
    }
    @Override public void onCallRemoved(Call call) {
        Call.Callback callback = callbacks.remove(call);
        if (callback != null) call.unregisterCallback(callback);
        calls.values().remove(call); confirmations.clear(); changed(); super.onCallRemoved(call);
    }
    private void changed() {
        verifyActions();
        revision++;
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (calls.isEmpty()) { manager.cancel(NOTICE); return; }
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Normal SIM calls", NotificationManager.IMPORTANCE_HIGH));
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED && android.os.Build.VERSION.SDK_INT >= 33) return;
        Call first = calls.values().iterator().next();
        for (Call candidate : calls.values()) if (candidate.getState() == Call.STATE_RINGING) { first = candidate; break; }
        boolean ringing = first.getState() == Call.STATE_RINGING;
        Intent intent = new Intent(this, SimCallActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent open = PendingIntent.getActivity(this, 412, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder notice = new Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.sym_action_call).setContentTitle(ringing ? "Incoming SIM call" : "SIM call in progress")
            .setContentText("Open JARVIS call controls · AI audio unavailable")
            .setCategory(Notification.CATEGORY_CALL).setVisibility(Notification.VISIBILITY_PRIVATE)
            .setContentIntent(open).setOngoing(true);
        if (ringing) notice.setFullScreenIntent(open, true);
        manager.notify(NOTICE, notice.build());
    }
    @Override public void onCallAudioStateChanged(CallAudioState state) { super.onCallAudioStateChanged(state);changed(); }
    static boolean audit(Context context, String action, String target, String status) {
        try {
            byte[] hash=MessageDigest.getInstance("SHA-256").digest(target.getBytes(StandardCharsets.UTF_8));
            StringBuilder hex=new StringBuilder();for(byte value:hash)hex.append(String.format("%02x",value));
            JSONObject item=new JSONObject().put("time",System.currentTimeMillis()).put("caller","phone_owner").put("tier","T3").put("action",action).put("target_hash",hex.toString()).put("approval","explicit_local_confirmation").put("status",status);
            try(java.io.FileOutputStream out=context.openFileOutput("sim-actions.jsonl",Context.MODE_APPEND)){out.write((item+"\n").getBytes(StandardCharsets.UTF_8));}
            return true;
        } catch(Exception e) { return false; }
    }
    static void watch(String id, String action, String target) {
        waiting.put(id,new Expected(action,target,android.os.SystemClock.elapsedRealtime()+15_000));
        latestReceipt=action+" requested; awaiting independent Telecom state.";revision++;
        new Handler(Looper.getMainLooper()).postDelayed(()->{if(active!=null)active.changed();},15_100);
    }
    private void verifyActions() {
        java.util.Iterator<Map.Entry<String,Expected>> iterator=waiting.entrySet().iterator();
        while(iterator.hasNext()) {
            Map.Entry<String,Expected> entry=iterator.next();Expected expected=entry.getValue();Call current=calls.get(entry.getKey());
            int state=current==null?Call.STATE_DISCONNECTED:current.getState();
            boolean verified=switch(expected.action) {
                case "ANSWER","UNHOLD"->state==Call.STATE_ACTIVE;
                case "END"->state==Call.STATE_DISCONNECTED;
                case "HOLD"->state==Call.STATE_HOLDING;
                case "MUTE"->getCallAudioState()!=null && getCallAudioState().isMuted();
                case "UNMUTE"->getCallAudioState()!=null && !getCallAudioState().isMuted();
                case "SPEAKER"->getCallAudioState()!=null && getCallAudioState().getRoute()==CallAudioState.ROUTE_SPEAKER;
                case "EARPIECE"->getCallAudioState()!=null && getCallAudioState().getRoute()==CallAudioState.ROUTE_EARPIECE;
                default->false;
            };
            if(verified || android.os.SystemClock.elapsedRealtime()>=expected.deadline) {
                String result=verified?"verified_by_telecom_state":"no_verified_result";
                if(!audit(this,expected.action,expected.target,result))result="result_audit_unavailable";
                latestReceipt=expected.action+": "+result;iterator.remove();
            }
        }
    }
    @Override public boolean onUnbind(Intent intent) {
        for (Map.Entry<Call, Call.Callback> entry : callbacks.entrySet()) entry.getKey().unregisterCallback(entry.getValue());
        callbacks.clear(); calls.clear(); confirmations.clear(); waiting.clear(); active = null; revision++;
        getSystemService(NotificationManager.class).cancel(NOTICE);
        return super.onUnbind(intent);
    }
}
