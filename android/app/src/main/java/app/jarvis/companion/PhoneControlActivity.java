package app.jarvis.companion;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.widget.*;

/** Permission UI is always owned by the human; this page never enables it itself. */
public final class PhoneControlActivity extends Activity {
    private TextView status;
    private TextView setup;
    private Button startButton;
    private ConnectionProfile profile;
    private String profileError="";
    private ControlPresentation presentation;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final Runnable refresh=new Runnable(){public void run(){render();handler.postDelayed(this,1000);}};
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);presentation=new ControlPresentation(saved==null?"":saved.getString("start_failure",""));LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(24),dp(48),dp(24),dp(24));box.setBackgroundColor(Color.rgb(17,18,16));
        TextView title=new TextView(this);title.setText("JARVIS · PHONE CONTROL");title.setTextSize(22);title.setTextColor(Color.rgb(220,193,138));box.addView(title);
        TextView scope=new TextView(this);scope.setText("Discover apps, open an app, Home. Back requires a separate reviewed desktop grant.\nVisible 15-minute sessions only. No screen text, typing, messages, calls or file transfer.");scope.setTextColor(Color.LTGRAY);scope.setPadding(0,dp(16),0,dp(16));box.addView(scope);
        setup=new TextView(this);setup.setTextColor(Color.LTGRAY);setup.setPadding(0,0,0,dp(12));box.addView(setup);
        status=new TextView(this);status.setTextColor(Color.rgb(220,193,138));status.setPadding(0,0,0,dp(16));box.addView(status);
        add(box,"1 · Accessibility settings",()->startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        add(box,"2 · Notification settings",()->{try{ControlNotifications.openSettings(this);}catch(Exception e){presentation.failed("Notification settings unavailable: "+e.getMessage());render();}});
        startButton=add(box,"3 · Review and start 15-minute session",()->new AlertDialog.Builder(this).setTitle("Allow this timed control session?")
            .setMessage("Android Accessibility grants access to screen content. This build supports app discovery, app opening, Home and optionally Back, restricted to your exact desktop grant. It checks window identity and password markers; it does not read or send screen text or passwords. Back is verified only when the active window changes; other results may be uncertain and are never retried automatically. Requested app names/packages and results go to your paired desktop over the existing secure connection. A visible notification offers STOP. The session ends on lock, disconnection, restart, Stop or after 15 minutes.")
            .setNegativeButton("Cancel",null).setPositiveButton("Start session",(d,w)->start()).show());
        add(box,"Stop / pause control",()->{presentation.starting();PhoneControlService.stopFromOwner();render();});
        add(box,"Review desktop connection",()->startActivity(new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)));
        ScrollView scroll=new ScrollView(this);scroll.addView(box);setContentView(scroll);
    }
    private int dp(int size){return Math.round(size*getResources().getDisplayMetrics().density);}
    private Button add(LinearLayout box,String title,Runnable action){
        Button b=new Button(this);b.setText(title);b.setTextSize(13);b.setAllCaps(false);b.setTextColor(Color.rgb(220,193,138));
        GradientDrawable background=new GradientDrawable();background.setColor(Color.rgb(29,30,26));background.setCornerRadius(dp(10));background.setStroke(dp(1),Color.rgb(66,63,51));b.setBackground(background);
        b.setOnClickListener(v->action.run());LinearLayout.LayoutParams layout=new LinearLayout.LayoutParams(-1,dp(56));layout.bottomMargin=dp(10);box.addView(b,layout);return b;
    }
    private void loadProfile(){
        profile=null;profileError="";
        try{
            String descriptor=getSharedPreferences("MainActivity",MODE_PRIVATE).getString("wifi_profile",null);
            profile=ConnectionProfile.loopback();
            if(descriptor==null&&!getString(R.string.jarvis_wifi_host).isEmpty())descriptor="https://"+getString(R.string.jarvis_wifi_host)+":8443#"+getString(R.string.jarvis_wifi_pin);
            if(descriptor!=null&&!descriptor.isEmpty())profile=ConnectionProfile.parse(descriptor);
        }catch(Exception e){profile=null;profileError="Review the desktop connection in JARVIS";}
    }
    private String readiness(){return ControlGuard.startProblem(PhoneControlService.connected(),ControlNotifications.allowed(this),!getSystemService(KeyguardManager.class).isKeyguardLocked(),new CredentialVault(this).hasStoredCredential());}
    private void render(){
        String problem=readiness();
        setup.setText("Accessibility: "+(PhoneControlService.connected()?"enabled":"off")+"\nControl notifications: "+(ControlNotifications.allowed(this)?"allowed":"off")+"\nPairing: "+(new CredentialVault(this).hasStoredCredential()?"saved":"missing")+"\nDesktop: "+(profile==null?"connection needs review":profile.label()));
        String detail=PhoneControlService.status();
        if(problem!=null)detail=problem+"\n"+detail;
        if(!profileError.isEmpty())detail=profileError+"\n"+detail;
        status.setText(presentation.render(detail));
        boolean canStart=problem==null&&profile!=null;
        startButton.setEnabled(canStart);startButton.setAlpha(canStart?1f:.45f);
    }
    private void start(){
        presentation.starting();
        try{
            loadProfile();String problem=readiness();
            if(problem!=null)throw new IllegalStateException(problem);
            if(profile==null)throw new IllegalStateException(profileError);
            PhoneControlService.begin(profile,new CredentialVault(this).read());
        }catch(Exception e){presentation.failed(e.getMessage());}
        render();
    }
    @Override protected void onResume(){super.onResume();loadProfile();handler.post(refresh);}
    @Override protected void onPause(){handler.removeCallbacks(refresh);super.onPause();}
    @Override protected void onSaveInstanceState(Bundle saved){saved.putString("start_failure",presentation.savedFailure());super.onSaveInstanceState(saved);}
}
