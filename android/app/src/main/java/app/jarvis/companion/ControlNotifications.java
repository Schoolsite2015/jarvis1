package app.jarvis.companion;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

/** Read-only readiness and user-driven notification settings; never grants access. */
final class ControlNotifications {
    static final String CHANNEL="phone_control";
    static void ensureChannel(Context context){context.getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel(CHANNEL,"JARVIS phone control",NotificationManager.IMPORTANCE_LOW));}
    static boolean allowed(Context context){
        if(Build.VERSION.SDK_INT>=33&&context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)return false;
        NotificationManager manager=context.getSystemService(NotificationManager.class);
        NotificationChannel channel=manager.getNotificationChannel(CHANNEL);
        return manager.areNotificationsEnabled()&&(channel==null||channel.getImportance()!=NotificationManager.IMPORTANCE_NONE);
    }
    static void openSettings(Activity activity){
        ensureChannel(activity);
        NotificationManager manager=activity.getSystemService(NotificationManager.class);
        boolean appAllowed=manager.areNotificationsEnabled()&&(Build.VERSION.SDK_INT<33||activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED);
        Intent intent=new Intent(appAllowed?Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS:Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE,activity.getPackageName());
        if(appAllowed)intent.putExtra(Settings.EXTRA_CHANNEL_ID,CHANNEL);
        try{activity.startActivity(intent);}catch(ActivityNotFoundException error){activity.startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+activity.getPackageName())));}
    }
}
