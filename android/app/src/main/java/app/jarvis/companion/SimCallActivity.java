package app.jarvis.companion;

import android.Manifest;
import android.app.*;
import android.app.role.RoleManager;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.telecom.*;
import android.text.InputType;
import android.view.WindowInsets;
import android.widget.*;
import java.util.Map;

/** Owner-operated SIM controls. No AI auto-answer, remote intents, call recording or audio bridge. */
@SuppressWarnings("deprecation")
public final class SimCallActivity extends Activity {
    private LinearLayout root;
    private TextView facts, callStatus;
    private EditText number;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private int seen = -1;
    private final Runnable update = new Runnable() {
        @Override public void run() { if (seen != SimCallService.revision) showCalls(); handler.postDelayed(this, 500); }
    };
    private LinearLayout live;
    private boolean defaultDialer() { return getSystemService(RoleManager.class).isRoleHeld(RoleManager.ROLE_DIALER); }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL); root.setPadding(24,24,24,24); root.setBackgroundColor(Color.rgb(17,18,16));
        root.setOnApplyWindowInsetsListener((view,insets) -> { android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()); view.setPadding(24+bars.left,24+bars.top,24+bars.right,24+bars.bottom);return insets; });
        ScrollView scroll = new ScrollView(this); scroll.addView(root); setContentView(scroll);
        add("JARVIS / SIM CALL CONTROLS", 20);
        add("Normal cellular calls only. JARVIS cannot hear or speak into your SIM call. AI answering is OFF.", 15);
        facts = add("", 13); facts.setContentDescription("SIM capability facts");
        button("Refresh device capabilities", this::refresh);
        button("Review call notification permission", () -> review("Allow normal incoming-call notifications? No microphone, contact or call-log permission is requested.", () -> {
            if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 33);
        }));
        button("Review optional default dialer", this::role);
        button("Restore Google Phone / default apps", () -> review("Open Android's default-app settings. Select Google Phone as your phone app there; JARVIS will not change it silently.", () -> startActivity(new Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))));
        button("Disable AI and cancel pending actions", () -> { SimCallService.confirmations.clear(); message("AI handling remains OFF. Pending confirmations cancelled. Normal calls continue until you explicitly end them."); });
        button("BUSY / AUTO AI answering unavailable", () -> {try{SimConfirmationBroker.requireAiMode("AUTO");}catch(IllegalStateException e){message(e.getMessage());}});
        add("Normal outgoing SIM call", 18);
        number = new EditText(this); number.setHint("Exact phone number"); number.setContentDescription("SIM destination"); number.setTextColor(Color.WHITE); number.setInputType(InputType.TYPE_CLASS_PHONE); root.addView(number);
        if (saved != null) number.setText(saved.getString("draft", ""));
        else if (Intent.ACTION_DIAL.equals(getIntent().getAction()) && getIntent().getData() != null && "tel".equals(getIntent().getData().getScheme())) number.setText(getIntent().getData().getSchemeSpecificPart());
        button("Review number in Google Phone", this::dial);
        add("This opens the original dialer with the reviewed number. You still press Call there. JARVIS does not place or claim an AI-conducted call.", 13);
        callStatus = add("", 14); live = new LinearLayout(this); live.setOrientation(LinearLayout.VERTICAL); root.addView(live);
        button("Back to paired chat", () -> { startActivity(new Intent(this, MainActivity.class)); finish(); });
        refresh(); showCalls();
    }
    private TextView add(String text, int size) { TextView v=new TextView(this);v.setText(text);v.setTextSize(size);v.setTextColor(Color.rgb(220,193,138));v.setPadding(0,12,0,12);root.addView(v);return v; }
    private void button(String text, Runnable action) { Button b=new Button(this);b.setText(text);b.setAllCaps(false);root.addView(b);b.setOnClickListener(v -> action.run()); }
    private void message(String text) { new AlertDialog.Builder(this).setMessage(text).setPositiveButton("OK", null).show(); }
    private void review(String text, Runnable approved) { new AlertDialog.Builder(this).setTitle("Review exact action").setMessage(text).setNegativeButton("Cancel",null).setPositiveButton("Confirm",(d,w) -> approved.run()).show(); }
    private void refresh() {
        TelecomManager telecom = getSystemService(TelecomManager.class);
        RoleManager roles = getSystemService(RoleManager.class);
        boolean calling = Build.VERSION.SDK_INT >= 33 ? getPackageManager().hasSystemFeature(PackageManager.FEATURE_TELEPHONY_CALLING) : getSystemService(android.telephony.TelephonyManager.class).isVoiceCapable();
        String original = telecom.getDefaultDialerPackage();
        if (original != null && !original.equals(getPackageName())) getSharedPreferences("sim_control",MODE_PRIVATE).edit().putString("original_dialer",original).apply();
        String text = "Device: "+Build.MANUFACTURER+" "+Build.MODEL+" · Android "+Build.VERSION.RELEASE+" / API "+Build.VERSION.SDK_INT
            +"\nTelecom calling feature: "+calling
            +"\nDialer role available: "+roles.isRoleAvailable(RoleManager.ROLE_DIALER)+"\nJARVIS default dialer: "+defaultDialer()
            +"\nCurrent default dialer: "+original
            +"\nCAPTURE_AUDIO_OUTPUT granted: "+(checkSelfPermission("android.permission.CAPTURE_AUDIO_OUTPUT")==PackageManager.PERMISSION_GRANTED)
            +"\nCALL_AUDIO_INTERCEPTION granted: "+(checkSelfPermission("android.permission.CALL_AUDIO_INTERCEPTION")==PackageManager.PERMISSION_GRANTED)
            +"\nAI SIM audio: unavailable. Answering a call does not grant its audio.";
        facts.setText(text);
    }
    private void role() {
        RoleManager roles=getSystemService(RoleManager.class);
        if (defaultDialer()) { message("JARVIS already holds the dialer role. AI cellular audio is still unavailable."); return; }
        if (!roles.isRoleAvailable(RoleManager.ROLE_DIALER)) { message("The dialer role is unavailable on this device."); return; }
        if (!getSystemService(NotificationManager.class).areNotificationsEnabled()) { message("Enable normal call notifications first, so incoming call controls remain reachable. Then review this role again."); return; }
        review("Replace Google Phone's incoming/ongoing call UI with JARVIS's experimental normal SIM controls? This permits receiving real Telecom call objects and showing caller ID when allowed. It does NOT provide AI cellular audio. No automatic answering is enabled. You can restore Google Phone through the default-app settings. Continue only for the approved device test.",
            () -> startActivityForResult(roles.createRequestRoleIntent(RoleManager.ROLE_DIALER), 42));
    }
    private void dial() {
        try {
            String target=SimConfirmationBroker.normalNumber(number.getText().toString());
            String original=getSharedPreferences("sim_control",MODE_PRIVATE).getString("original_dialer", "");
            if (original.isEmpty() || original.equals(getPackageName())) throw new IllegalStateException("Original dialer unavailable. Restore Google Phone in Android settings first.");
            String ticket=SimCallService.confirmations.preview("outgoing",target,"OPEN_DIALER",0,SystemClock.elapsedRealtime());
            new AlertDialog.Builder(this).setTitle("Review normal SIM destination").setMessage("Number: "+target+"\nOpen the original dialer? No call is placed yet. Press Call there to authorize the actual cellular call. No AI conversation will occur.")
                .setNegativeButton("Cancel",(d,w)->SimCallService.confirmations.cancel(ticket))
                .setOnCancelListener(d->SimCallService.confirmations.cancel(ticket))
                .setPositiveButton("Open dialer",(d,w)->{
                    if (!SimCallService.confirmations.consumeOwnerConfirmation(ticket,"outgoing",target,"OPEN_DIALER",0,SystemClock.elapsedRealtime())) { message("Confirmation expired or cancelled. Review again.");return; }
                    try { if(!SimCallService.audit(this,"OPEN_DIALER",target,"confirmed_before_dispatch")){message("Local audit unavailable; no dialer opened.");return;}startActivity(new Intent(Intent.ACTION_DIAL,Uri.fromParts("tel",target,null)).setPackage(original)); }
                    catch (RuntimeException e) { message("Original dialer unavailable; no call was placed."); }
                }).show();
        } catch (IllegalArgumentException | IllegalStateException e) { message(e.getMessage()); }
    }
    private static String state(int value) {
        return switch(value) {case Call.STATE_RINGING->"Ringing";case Call.STATE_ACTIVE->"Active";case Call.STATE_HOLDING->"On hold";case Call.STATE_DIALING->"Dialing";case Call.STATE_CONNECTING->"Connecting";case Call.STATE_DISCONNECTED->"Disconnected";case Call.STATE_DISCONNECTING->"Disconnecting";default->"Telecom state "+value;};
    }
    private void showCalls() {
        seen=SimCallService.revision; live.removeAllViews();
        callStatus.setText((SimCallService.calls.isEmpty()?"No actual Telecom calls received by JARVIS. Incoming control needs an approved default-dialer role.":"Actual SIM calls · AI audio unavailable")+"\n"+SimCallService.latestReceipt);
        for (Map.Entry<String,Call> entry : SimCallService.calls.entrySet()) {
            String id=entry.getKey();Call call=entry.getValue();
            TextView label=new TextView(this);label.setTextColor(Color.WHITE);label.setText(SimCallService.target(call)+" · "+state(call.getState()));label.setTextSize(18);live.addView(label);
            if (call.getState()==Call.STATE_RINGING) actionButton("Review answer as normal call",id,"ANSWER");
            if (call.getState()!=Call.STATE_DISCONNECTED) actionButton("Review end / decline this call",id,"END");
            if (call.getState()==Call.STATE_ACTIVE && call.getDetails()!=null && call.getDetails().can(Call.Details.CAPABILITY_HOLD)) actionButton("Review hold this call",id,"HOLD");
            if (call.getState()==Call.STATE_HOLDING) actionButton("Review resume this call",id,"UNHOLD");
            if(call.getState()==Call.STATE_ACTIVE && SimCallService.active!=null) {
                CallAudioState audio=SimCallService.active.getCallAudioState();
                if(audio!=null) {
                    actionButton(audio.isMuted()?"Review unmute microphone":"Review mute microphone",id,audio.isMuted()?"UNMUTE":"MUTE");
                    if((audio.getSupportedRouteMask() & CallAudioState.ROUTE_SPEAKER)!=0)actionButton("Review speaker output",id,"SPEAKER");
                    if((audio.getSupportedRouteMask() & CallAudioState.ROUTE_EARPIECE)!=0)actionButton("Review earpiece output",id,"EARPIECE");
                }
                LinearLayout tones=new LinearLayout(this);live.addView(tones);
                for(char digit:"123456789*0#".toCharArray()) {
                    if(tones.getChildCount()==3){tones=new LinearLayout(this);live.addView(tones);}
                    Button tone=new Button(this);tone.setText(String.valueOf(digit));tones.addView(tone,new LinearLayout.LayoutParams(0,-2,1));tone.setOnClickListener(v->callAction(id,"TONE:"+digit));
                }
            }
        }
    }
    private void actionButton(String label, String id, String action) { Button b=new Button(this);b.setText(label);b.setAllCaps(false);live.addView(b);b.setOnClickListener(v->callAction(id,action)); }
    private void callAction(String id, String action) {
        Call call=SimCallService.calls.get(id);
        if (call==null || !defaultDialer()) { message("Call no longer available to JARVIS.");return; }
        String target=SimCallService.target(call);int expected=call.getState();
        String ticket=SimCallService.confirmations.preview(id,target,action,expected,SystemClock.elapsedRealtime());
        new AlertDialog.Builder(this).setTitle("Confirm exact SIM action").setMessage(action+"\nCaller: "+target+"\nCall: "+id+"\nState: "+state(expected)+"\nNormal cellular action only. JARVIS cannot hear or speak into this call.")
            .setNegativeButton("Cancel",(d,w)->SimCallService.confirmations.cancel(ticket))
            .setOnCancelListener(d->SimCallService.confirmations.cancel(ticket))
            .setPositiveButton("Confirm "+action,(d,w)->{
                Call current=SimCallService.calls.get(id);
                if (current==null || !defaultDialer() || !SimCallService.confirmations.consumeOwnerConfirmation(ticket,id,SimCallService.target(current),action,current.getState(),SystemClock.elapsedRealtime())) { message("Call/state changed or confirmation expired. No action taken.");return; }
                try {
                    if(!SimCallService.audit(this,action,target,"confirmed_before_dispatch")){message("Local audit unavailable; no call action dispatched.");return;}
                    if(!action.startsWith("TONE:"))SimCallService.watch(id,action,target);
                    switch(action) {
                        case "ANSWER"->current.answer(VideoProfile.STATE_AUDIO_ONLY);case "END"->current.disconnect();case "HOLD"->current.hold();case "UNHOLD"->current.unhold();
                        case "MUTE"->SimCallService.active.setMuted(true);case "UNMUTE"->SimCallService.active.setMuted(false);
                        case "SPEAKER"->SimCallService.active.setAudioRoute(CallAudioState.ROUTE_SPEAKER);case "EARPIECE"->SimCallService.active.setAudioRoute(CallAudioState.ROUTE_EARPIECE);
                        default->{if(!action.matches("TONE:[0-9*#]"))throw new IllegalArgumentException("Unsupported call action");current.playDtmfTone(action.charAt(5));handler.postDelayed(()->{try{current.stopDtmfTone();}catch(RuntimeException ignored){}},200);}
                    }
                    message("Action sent to Android Telecom. The displayed live state must change before it is considered successful.");
                } catch (RuntimeException e) { SimCallService.audit(this,action,target,"unavailable");message("Telecom action unavailable. No success is claimed."); }
            }).show();
    }
    @Override protected void onResume(){super.onResume();if(facts!=null)refresh();handler.post(update);}
    @Override protected void onPause(){handler.removeCallbacks(update);SimCallService.confirmations.clear();super.onPause();}
    @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);refresh();seen=-1;}
    @Override protected void onSaveInstanceState(Bundle state){state.putString("draft",number.getText().toString());super.onSaveInstanceState(state);}
}
