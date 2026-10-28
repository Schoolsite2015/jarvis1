package app.jarvis.companion;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.view.View;
import android.view.WindowInsets;
import android.widget.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private final int amber = Color.rgb(220,193,138), muted = Color.rgb(157,159,149);
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final CompanionApi api = new CompanionApi();
    private CredentialVault vault;
    private ConnectionProfile profile = ConnectionProfile.loopback();
    private String token = "";
    private TextView status, transcript;
    private EditText code, message;
    private Button send, pair, check, network;
    private ScrollView conversationScroll;
    private boolean busy = false;
    private String configurationError = "";

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved); vault = new CredentialVault(this);
        try {
            String configured=getPreferences(MODE_PRIVATE).getString("wifi_profile",null);
            if(configured==null && !getString(R.string.jarvis_wifi_host).isEmpty()) configured="https://"+getString(R.string.jarvis_wifi_host)+":8443#"+getString(R.string.jarvis_wifi_pin);
            if(configured!=null && !configured.isEmpty()) profile=ConnectionProfile.parse(configured);
            api.configure(profile);
        } catch(Exception e) { profile=ConnectionProfile.loopback(); configurationError="Wi-Fi configuration is invalid. Open Connection to review your desktop address."; }
        LinearLayout root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL); root.setBackgroundColor(Color.rgb(17,18,16));
        root.setOnApplyWindowInsetsListener((view,insets) -> {
            android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
            view.setPadding(dp(24)+bars.left,dp(18)+bars.top,dp(24)+bars.right,dp(12)+bars.bottom); return insets;
        });
        TextView brand = text("J A R V I S", 14, amber); brand.setTypeface(Typeface.MONOSPACE, Typeface.BOLD); root.addView(brand);
        TextView title = text("Your assistant.\nWithin reach.", 30, Color.WHITE); title.setPadding(0,dp(18),0,dp(14)); root.addView(title);
        status = text("Not paired · "+profile.label(), 12, muted); status.setContentDescription("Connection status"); root.addView(status);
        network=button("Connection · "+profile.label()); network.setOnClickListener(v -> network()); root.addView(network,new LinearLayout.LayoutParams(-1,dp(44)));
        Button control=button("Phone app control · permission required");control.setOnClickListener(v->startActivity(new android.content.Intent(this,PhoneControlActivity.class)));root.addView(control,new LinearLayout.LayoutParams(-1,dp(44)));
        TextView scope = text("PAIRED LOCAL DESKTOP AI\nApp control requires separate desktop approval and a timed phone session. Calls remain on hold.",11,muted); scope.setPadding(0,dp(12),0,dp(12)); root.addView(scope);
        code = input("Desktop pairing code",true); code.setContentDescription("Desktop pairing code"); code.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD); code.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(6)}); code.setSaveEnabled(false); root.addView(code);
        LinearLayout controls = new LinearLayout(this);
        pair = button("Pair desktop"); pair.setOnClickListener(v -> pair()); controls.addView(pair,new LinearLayout.LayoutParams(0,dp(48),1));
        check = button("Check connection"); check.setOnClickListener(v -> check()); controls.addView(check,new LinearLayout.LayoutParams(0,dp(48),1)); root.addView(controls);
        ScrollView scroll = new ScrollView(this); scroll.setFillViewport(true); conversationScroll=scroll;
        transcript = text(saved == null ? "Pair with your desktop to begin. Chat history stays in this session." : saved.getString("transcript",""),15,Color.rgb(225,226,216));
        transcript.setTextIsSelectable(true); transcript.setPadding(0,dp(16),0,dp(16)); scroll.addView(transcript); root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        message = input("Message JARVIS",false); message.setContentDescription("Message JARVIS"); message.setMaxLines(4); message.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(2000)}); root.addView(message);
        send = button("Send message"); send.setOnClickListener(v -> send()); root.addView(send,new LinearLayout.LayoutParams(-1,dp(50)));
        setContentView(root);
        try { token = vault.read(); if (!token.isEmpty()) { code.setVisibility(View.GONE); if(saved==null) transcript.setText("Desktop pairing restored. Chat history stays in this session."); if(configurationError.isEmpty()) check(); else status.setText(configurationError); } } catch(Exception e) { status.setText("Stored credential unavailable. Pair again."); }
    }
    private TextView text(String value,int size,int color) { TextView view=new TextView(this); view.setText(value); view.setTextSize(size); view.setTextColor(color); view.setLineSpacing(dp(3),1); return view; }
    private EditText input(String hint,boolean numeric) { EditText view=new EditText(this); view.setHint(hint); view.setTextColor(Color.WHITE); view.setHintTextColor(muted); view.setTextSize(15); view.setPadding(dp(12),dp(10),dp(12),dp(10)); view.setBackground(surface()); return view; }
    private GradientDrawable surface() { GradientDrawable drawable=new GradientDrawable(); drawable.setColor(Color.rgb(29,30,26)); drawable.setCornerRadius(dp(10)); drawable.setStroke(dp(1),Color.rgb(66,63,51)); return drawable; }
    private Button button(String label) { Button view=new Button(this); view.setText(label); view.setTextColor(amber); view.setTextSize(12); view.setAllCaps(false); view.setBackground(surface()); return view; }
    private int dp(int value) { return Math.round(value*getResources().getDisplayMetrics().density); }
    private void working(boolean value) { busy=value; send.setEnabled(!value); pair.setEnabled(!value); check.setEnabled(!value); network.setEnabled(!value); message.setEnabled(!value); code.setEnabled(!value); }
    private void network() {
        EditText address=input("Secure Wi-Fi connection address",false); address.setText(profile.descriptor()); address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        LinearLayout panel=new LinearLayout(this); panel.setOrientation(LinearLayout.VERTICAL); panel.setPadding(dp(20),dp(12),dp(20),0);
        panel.addView(text("Copy the complete connection address from desktop Settings → Android companion. Verify the desktop identity before changing it. Your existing pairing will be preserved.",14,muted)); panel.addView(address);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Connect over Wi-Fi").setView(panel).setNegativeButton("Cancel",null).setNeutralButton("Use USB",(d,w) -> { profile=ConnectionProfile.loopback(); api.configure(profile); getPreferences(MODE_PRIVATE).edit().putString("wifi_profile","").apply(); network.setText("Connection · "+profile.label()); check(); }).setPositiveButton("Review connection",null).create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            try {
                ConnectionProfile proposed=ConnectionProfile.parse(address.getText().toString());
                new AlertDialog.Builder(this).setTitle("Trust this desktop?").setMessage(proposed.base+"\n\nCertificate SHA-256:\n"+proposed.fingerprint+"\n\nCompare with the trusted desktop before connecting. This permits sending your device credential to this desktop.").setNegativeButton("Cancel",null).setPositiveButton("Connect",(confirm,w) -> {
                    profile=proposed; api.configure(profile); getPreferences(MODE_PRIVATE).edit().putString("wifi_profile",profile.descriptor()).apply(); network.setText("Connection · "+profile.label()); dialog.dismiss(); check();
                }).show();
            } catch(Exception e) { address.setError(e.getMessage()); }
        })); dialog.show();
    }
    private interface Operation { void run() throws Exception; }
    private void run(Operation operation) {
        if (busy) return; working(true);
        worker.execute(() -> { try { operation.run(); } catch(Exception e) { runOnUiThread(() -> status.setText("Unavailable · " + (e instanceof java.net.ConnectException || e instanceof java.net.SocketTimeoutException ? "Check desktop JARVIS, Wi-Fi gateway and network connection." : e.getMessage()))); }
            finally { runOnUiThread(() -> { if (!isDestroyed()) working(false); }); } });
    }
    private void pair() {
        if(code.getVisibility()!=View.VISIBLE) { code.setVisibility(View.VISIBLE); status.setText("Enter a new desktop code to pair again."); return; }
        String value=code.getText().toString().trim(); if(value.length()!=6) { status.setText("Enter the six-digit desktop code."); return; }
        status.setText("Pairing…");
        run(() -> { JSONObject result=api.call("POST","enroll",value,new JSONObject()); String next=result.getString("token"); vault.save(next); token=next;
            runOnUiThread(() -> { code.setText(""); code.setVisibility(View.GONE); status.setText("Paired · " + result.optString("name") + " · chat only"); transcript.setText("Desktop paired. Try: What time is it?"); }); });
    }
    private void check() {
        if(token.isEmpty()) { status.setText("Pair with a desktop code first."); return; }
        status.setText("Checking desktop…");
        run(() -> { JSONObject result=api.call("GET","status",token,null);
            runOnUiThread(() -> status.setText(result.optBoolean("halted") ? "Desktop emergency stop is active" : "Connected · "+profile.label()+" · " + result.optString("model") + (result.optBoolean("model_available") ? " · AI online" : " · selected AI unavailable"))); });
    }
    private void send() {
        String value=message.getText().toString().trim(); if(value.isEmpty()) return;
        if(token.isEmpty()) { status.setText("Pair with your desktop first."); return; }
        status.setText("JARVIS is thinking…");
        run(() -> { JSONObject result=api.call("POST","chat",token,new JSONObject().put("text",value));
            runOnUiThread(() -> { transcript.append("\n\nYOU\n"+value+"\n\nJARVIS · "+result.optString("source","unavailable")+"\n"+result.optString("text")); message.setText(""); status.setText("Connected · "+profile.label()+" · "+result.optString("model")); conversationScroll.post(() -> conversationScroll.fullScroll(View.FOCUS_DOWN)); }); });
    }
    @Override protected void onSaveInstanceState(Bundle state) { state.putString("transcript",transcript.getText().toString()); super.onSaveInstanceState(state); }
    @Override protected void onDestroy() { api.cancel(); worker.shutdownNow(); super.onDestroy(); }
}
