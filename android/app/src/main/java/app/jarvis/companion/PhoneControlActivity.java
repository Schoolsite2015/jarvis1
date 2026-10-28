package app.jarvis.companion;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.os.*;
import android.widget.*;

/** Permission UI is always owned by the human; this page never enables it itself. */
public final class PhoneControlActivity extends Activity {
    private TextView status;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final Runnable refresh=new Runnable(){public void run(){status.setText("Accessibility: "+(PhoneControlService.connected()?"enabled":"off")+"\n"+PhoneControlService.status());handler.postDelayed(this,1000);}};
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(24),dp(48),dp(24),dp(24));box.setBackgroundColor(Color.rgb(17,18,16));
        TextView title=new TextView(this);title.setText("JARVIS · PHONE CONTROL");title.setTextSize(22);title.setTextColor(Color.rgb(220,193,138));box.addView(title);
        TextView scope=new TextView(this);scope.setText("Discover apps, open an app, Home.\nRequires desktop approval and a visible 15-minute session. No screen text, typing, messages, calls or file transfer.");scope.setTextColor(Color.LTGRAY);scope.setPadding(0,dp(16),0,dp(16));box.addView(scope);
        status=new TextView(this);status.setTextColor(Color.WHITE);box.addView(status);
        add(box,"1 · Accessibility settings",()->startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        add(box,"2 · Allow control notifications",()->{if(Build.VERSION.SDK_INT>=33)requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},410);});
        add(box,"3 · Review and start 15-minute session",()->new AlertDialog.Builder(this).setTitle("Allow this timed control session?")
            .setMessage("Android Accessibility grants access to screen content. This build checks window identity and password markers, and supports app discovery, app launch and Home only. It does not read or send screen text or passwords. Requested app names/packages and results go to your paired desktop over the existing secure connection. A visible notification offers STOP. The session ends on lock, disconnection, restart, Stop or after 15 minutes.")
            .setNegativeButton("Cancel",null).setPositiveButton("Start session",(d,w)->start()).show());
        add(box,"STOP / PAUSE CONTROL",PhoneControlService::stopFromOwner);
        ScrollView scroll=new ScrollView(this);scroll.addView(box);setContentView(scroll);
    }
    private int dp(int size){return Math.round(size*getResources().getDisplayMetrics().density);}
    private void add(LinearLayout box,String title,Runnable action){Button b=new Button(this);b.setText(title);b.setTextColor(Color.rgb(220,193,138));b.setOnClickListener(v->action.run());box.addView(b,new LinearLayout.LayoutParams(-1,dp(56)));}
    private void start(){
        try{
            String descriptor=getSharedPreferences("MainActivity",MODE_PRIVATE).getString("wifi_profile",null);
            ConnectionProfile profile=ConnectionProfile.loopback();
            if(descriptor==null&&!getString(R.string.jarvis_wifi_host).isEmpty())descriptor="https://"+getString(R.string.jarvis_wifi_host)+":8443#"+getString(R.string.jarvis_wifi_pin);
            if(descriptor!=null&&!descriptor.isEmpty())profile=ConnectionProfile.parse(descriptor);
            PhoneControlService.begin(profile,new CredentialVault(this).read());
        }catch(Exception e){status.setText("Unavailable · "+e.getMessage());}
    }
    @Override protected void onResume(){super.onResume();handler.post(refresh);}
    @Override protected void onPause(){handler.removeCallbacks(refresh);super.onPause();}
}
