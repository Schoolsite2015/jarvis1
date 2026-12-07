package app.jarvis.companion;
public final class ControlStopReceiver extends android.content.BroadcastReceiver {
    @Override public void onReceive(android.content.Context context,android.content.Intent intent){PhoneControlService.stopFromOwner();}
}
