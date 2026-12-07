package app.jarvis.companion;

import android.accessibilityservice.AccessibilityService;
import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.os.*;
import android.view.accessibility.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import org.json.*;

/** Explicit timed session only; optional, separately granted screen interaction. */
public final class PhoneControlService extends AccessibilityService {
    private static volatile PhoneControlService instance;
    private static volatile String message="Control off";
    private static final int NOTICE=410;
    private final ControlGuard guard=new ControlGuard();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final CompanionApi api=new CompanionApi();
    private final AtomicReference<JSONObject> pending=new AtomicReference<>();
    private volatile String sessionId="";
    private volatile boolean executing;
    private volatile boolean uiEnabled;
    private final UiAutomation uiAutomation=new UiAutomation(this::shield,main);
    public static boolean connected(){return instance!=null;}
    public static String status(){PhoneControlService s=instance;return message+(s!=null&&s.guard.remaining(SystemClock.elapsedRealtime())>0?" · "+s.guard.remaining(SystemClock.elapsedRealtime())/1000+"s left":"");}
    public static void stopFromOwner(){PhoneControlService s=instance;if(s!=null)s.stopSession("Stopped on phone");}
    public static void begin(ConnectionProfile profile,String token){PhoneControlService s=instance;if(s==null)throw new IllegalStateException("Enable JARVIS Accessibility first");s.startSession(profile,token);}
    public static void begin(ConnectionProfile profile,String token,boolean screen){PhoneControlService s=instance;if(s==null)throw new IllegalStateException("Enable JARVIS Accessibility first");s.uiEnabled=screen;s.startSession(profile,token);}
    @Override protected void onServiceConnected(){getSystemService(NotificationManager.class).cancel(NOTICE);instance=this;message="Accessibility ready · control off";}
    @Override public void onAccessibilityEvent(AccessibilityEvent event){/* No passive screen collection. */}
    @Override public void onInterrupt(){stopSession("Accessibility interrupted");}
    @Override public void onDestroy(){stopSession("Service stopped");instance=null;worker.shutdownNow();super.onDestroy();}

    private boolean ready(){
        return !getSystemService(KeyguardManager.class).isKeyguardLocked() && ControlNotifications.allowed(this);
    }
    private boolean noticeVisible(){for(android.service.notification.StatusBarNotification n:getSystemService(NotificationManager.class).getActiveNotifications())if(n.getId()==NOTICE)return true;return false;}
    private void startSession(ConnectionProfile profile,String token){
        String problem=ControlGuard.startProblem(true,ControlNotifications.allowed(this),!getSystemService(KeyguardManager.class).isKeyguardLocked(),!token.isEmpty());
        if(problem!=null)throw new IllegalStateException(problem);
        stopSession("Starting a new session");
        api.configure(profile);pending.set(null);executing=false;sessionId=UUID.randomUUID().toString();
        long epoch=guard.start(SystemClock.elapsedRealtime());String sid=sessionId;
        NotificationManager n=getSystemService(NotificationManager.class);
        ControlNotifications.ensureChannel(this);
        PendingIntent stop=PendingIntent.getBroadcast(this,0,new Intent(this,ControlStopReceiver.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent open=PendingIntent.getActivity(this,1,new Intent(this,PhoneControlActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        n.notify(NOTICE,new Notification.Builder(this,"phone_control").setSmallIcon(android.R.drawable.ic_menu_view)
            .setContentTitle(uiEnabled?"JARVIS screen control is on":"JARVIS phone control is on").setContentText(uiEnabled?"Visible timed session · screen text shared with paired PC · STOP anytime":"Timed session · only desktop-approved app/navigation actions")
            .setOngoing(true).setContentIntent(open).setDeleteIntent(stop).setTimeoutAfter(900000)
            .addAction(new Notification.Action.Builder(null,"STOP",stop).build()).build());
        message="Preparing visible control notification…";
        worker.execute(()->{
            boolean first=true;
            try{
                // Android posts notifications asynchronously. Wait for the actual
                // notification before any device handshake, without weakening Stop.
                long noticeDeadline=SystemClock.elapsedRealtime()+2500;
                while(!guard.noticeReady(epoch,SystemClock.elapsedRealtime(),ready(),noticeVisible())){
                    if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                    if(!ready()||SystemClock.elapsedRealtime()>=noticeDeadline)throw new IllegalStateException("Control notification is not visible. Review Notification settings");
                    Thread.sleep(100);
                }
                message="Connecting control session…";
                while(guard.active(epoch,SystemClock.elapsedRealtime())){
                    if(!guard.noticeReady(epoch,SystemClock.elapsedRealtime(),ready(),noticeVisible()))throw new IllegalStateException("Control notification unavailable or phone locked");
                    JSONObject receipt=pending.get();
                    JSONObject body=new JSONObject().put("session_id",sid).put("start",first).put("ready",true)
                        .put("supported_actions",new JSONArray(Arrays.asList(ControlGuard.supported(uiEnabled))));
                    if(receipt!=null)body.put("receipt",receipt);
                    JSONObject response=api.call("POST","control/poll",token,body);
                    if(!guard.responseCurrent(epoch,SystemClock.elapsedRealtime(),sid,sessionId))return;
                    first=false;
                    if(receipt!=null)pending.compareAndSet(receipt,null);
                    if(!response.optBoolean("active")){stopSession(response.optString("message","Stopped by desktop"));break;}
                    if(!guard.active(epoch,SystemClock.elapsedRealtime()))break;
                    message=executing?"Executing phone task":"Control on · waiting for a command";
                    JSONObject task=response.optJSONObject("task");
                    if(task!=null)main.post(()->execute(task,epoch));
                    Thread.sleep(1000);
                }
            }catch(Exception e){if(sid.equals(sessionId))stopSession("Control stopped · "+e.getMessage());}
            finally{
                if(sid.equals(sessionId)){
                    if(guard.expired(SystemClock.elapsedRealtime()))message="Timed session ended";
                    try{api.call("POST","control/poll",token,new JSONObject().put("session_id",sid).put("ready",false).put("supported_actions",new JSONArray(Arrays.asList(ControlGuard.supported(uiEnabled)))));}catch(Exception ignored){/* Offline is shown; no action is retried. */}
                    stopSession(message);
                }
            }
        });
    }
    private void stopSession(String reason){guard.stop();api.cancel();pending.set(null);main.post(uiAutomation::clear);message=reason;getSystemService(NotificationManager.class).cancel(NOTICE);}

    private AccessibilityNodeInfo freshRoot(){
        try{
            // A cached active window can outlive Back. Read a current observation,
            // never infer completion from Android merely accepting the action.
            if(Build.VERSION.SDK_INT>=33&&!clearCache())return null;
            AccessibilityNodeInfo root=getRootInActiveWindow();
            return root!=null&&root.refresh()?root:null;
        }catch(RuntimeException unavailable){return null;}
    }
    private String foreground(){AccessibilityNodeInfo root=freshRoot();return root==null||root.getPackageName()==null?"":root.getPackageName().toString();}
    private AccessibilityNodeInfo shield(){return shield(false);}
    private AccessibilityNodeInfo shield(boolean allowUnavailable){
        if(!ready())throw new IllegalStateException("Phone locked or control alerts unavailable");
        AccessibilityNodeInfo root=freshRoot();
        if(root==null){if(allowUnavailable)return null;throw new IllegalStateException("Current window unavailable");}
        String pkg=String.valueOf(root.getPackageName()),label="";
        try{label=getPackageManager().getApplicationLabel(getPackageManager().getApplicationInfo(pkg,0)).toString();}catch(PackageManager.NameNotFoundException ignored){}
        if(ControlGuard.protectedApp(pkg,label))throw new IllegalStateException("Protected window; no action executed");
        ArrayDeque<AccessibilityNodeInfo> nodes=new ArrayDeque<>();nodes.add(root);int count=0;
        while(!nodes.isEmpty()&&count++<500){
            AccessibilityNodeInfo node=nodes.remove();if(node.isPassword())throw new IllegalStateException("Password field shielded; no action executed");
            if(node.getChildCount()>500)throw new IllegalStateException("Window safety inspection exceeds limit");
            for(int i=0;i<node.getChildCount();i++){AccessibilityNodeInfo child=node.getChild(i);if(child!=null)nodes.add(child);if(nodes.size()>500)throw new IllegalStateException("Window safety inspection exceeds limit");}
        }
        if(!nodes.isEmpty())throw new IllegalStateException("Window safety inspection exceeds limit");
        return root;
    }
    private List<ResolveInfo> apps(){
        List<ResolveInfo> all=getPackageManager().queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER),0);
        LinkedHashMap<String,ResolveInfo> unique=new LinkedHashMap<>();
        for(ResolveInfo r:all){String p=r.activityInfo.packageName,l=r.loadLabel(getPackageManager()).toString();if(r.activityInfo.enabled&&r.activityInfo.exported&&!ControlGuard.protectedApp(p,l))unique.putIfAbsent(p,r);}
        List<ResolveInfo> result=new ArrayList<>(unique.values());result.sort(Comparator.comparing(r->r.loadLabel(getPackageManager()).toString()));return result;
    }
    private void execute(JSONObject task,long epoch){
        if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
        if(executing){stopSession("Overlapping phone task refused");return;}
        try{
            String id=task.getString("task_id"),lease=task.getString("lease"),action=task.getString("action"),query=task.optString("query");
            if(id.isEmpty()||id.length()>160||lease.isEmpty()||lease.length()>64||query.length()>100||!ControlGuard.allowed(action))throw new IllegalStateException("Unsupported task schema");
            if(!Arrays.asList(ControlGuard.supported(uiEnabled)).contains(action))throw new IllegalStateException("Screen control was not enabled for this phone session");
            android.content.SharedPreferences claims=getSharedPreferences("phone_control_claims",MODE_PRIVATE);
            if(claims.contains(id)){finish(task,"uncertain",false,"Task already claimed; no action repeated",null);return;}
            if(claims.getAll().size()>=4096)throw new IllegalStateException("Task receipt store is full; no action executed");
            if(!claims.edit().putString(id,lease).commit())throw new IllegalStateException("Cannot persist task claim; no action executed");
            shield();executing=true;
            if(action.equals("observe_screen")||action.equals("tap_element")||action.equals("scroll_ui")||action.equals("type_text")||action.equals("submit_search")){
                UiAutomation.Completion done=(status,verified,detail,code,screen)->{
                    if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                    finishUi(task,status,verified,detail,code,screen);
                };
                if(action.equals("observe_screen"))uiAutomation.observe(()->guard.active(epoch,SystemClock.elapsedRealtime())&&ready()&&noticeVisible(),done);
                else uiAutomation.act(action,task.getJSONObject("ui"),()->guard.active(epoch,SystemClock.elapsedRealtime())&&ready()&&noticeVisible(),done);
                return;
            }
            if(action.equals("navigate_recents")){
                AccessibilityNodeInfo before=shield();String pkg=String.valueOf(before.getPackageName());int window=before.getWindowId();
                if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                if(!performGlobalAction(GLOBAL_ACTION_RECENTS))throw new IllegalStateException("Android refused Recents");
                main.postDelayed(()->{
                    if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                    AccessibilityNodeInfo current=freshRoot();boolean changed=current!=null&&ControlGuard.windowChanged(pkg,window,String.valueOf(current.getPackageName()),current.getWindowId());
                    finish(task,changed?"completed":"uncertain",changed,changed?"Recents changed the active window; protected controls remain unavailable":"Recents accepted but window change unverified; no retry",null);
                },700);return;
            }
            if(action.equals("list_apps")){
                JSONArray list=new JSONArray();List<ResolveInfo> found=apps();
                for(ResolveInfo r:found.subList(0,Math.min(25,found.size()))){String label=r.loadLabel(getPackageManager()).toString();list.put(new JSONObject().put("label",label.substring(0,Math.min(80,label.length()))).put("package",r.activityInfo.packageName));}
                finish(task,"completed",true,"Found "+found.size()+" launchable apps; showing up to 25",list);return;
            }
            if(action.equals("navigate_back")){
                AccessibilityNodeInfo before=shield();
                if(before.getPackageName()==null)throw new IllegalStateException("Current window identity unavailable; Back not executed");
                String beforePackage=String.valueOf(before.getPackageName());int beforeWindow=before.getWindowId();
                if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                if(!performGlobalAction(GLOBAL_ACTION_BACK))throw new IllegalStateException("Android refused Back");
                verifyBack(task,epoch,beforePackage,beforeWindow,SystemClock.elapsedRealtime()+8000);return;
            }
            String target;
            if(action.equals("navigate_home")){
                ResolveInfo home=getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),PackageManager.MATCH_DEFAULT_ONLY);
                if(home==null||home.activityInfo.packageName.equals("android"))throw new IllegalStateException("Default Home app unavailable");
                target=home.activityInfo.packageName;
                if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                if(!performGlobalAction(GLOBAL_ACTION_HOME))throw new IllegalStateException("Android refused Home");
            }else{
                String needle=ControlGuard.normalized(query);if(needle.isEmpty())throw new IllegalStateException("Provide an app name");
                List<ResolveInfo> exact=new ArrayList<>(),partial=new ArrayList<>();
                for(ResolveInfo r:apps()){String label=ControlGuard.normalized(r.loadLabel(getPackageManager()).toString()),pkg=ControlGuard.normalized(r.activityInfo.packageName);if(label.equals(needle)||pkg.equals(needle))exact.add(r);else if(label.contains(needle))partial.add(r);}
                List<ResolveInfo> matches=exact.isEmpty()?partial:exact;
                if(matches.size()!=1){finish(task,matches.isEmpty()?"failed":"ambiguous",false,matches.isEmpty()?"No installed launcher app matches":"Several apps match; specify the exact app name",null);return;}
                target=matches.get(0).activityInfo.packageName;
                if(target.equals(foreground())){finish(task,"completed",true,"Verified app already in foreground: "+target,null);return;}
                Intent launch=getPackageManager().getLaunchIntentForPackage(target);
                if(launch==null||launch.getComponent()==null||!launch.getComponent().getPackageName().equals(target))throw new IllegalStateException("Launcher identity unavailable");
                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
                if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
                startActivity(launch);
            }
            verify(task,epoch,target,SystemClock.elapsedRealtime()+8000);
        }catch(Exception e){finish(task,"failed",false,"Unavailable · "+e.getMessage(),null);}
    }
    private void verify(JSONObject task,long epoch,String target,long deadline){
        if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
        String observed=foreground();
        if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
        if(target.equals(observed)){finish(task,"completed",true,"Verified foreground app: "+target,null);return;}
        if(SystemClock.elapsedRealtime()>=deadline){finish(task,"uncertain",false,"Expected foreground app not verified; no retry performed",null);return;}
        main.postDelayed(()->verify(task,epoch,target,deadline),150);
    }
    private void verifyBack(JSONObject task,long epoch,String beforePackage,int beforeWindow,long deadline){
        if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
        AccessibilityNodeInfo after;
        try{
            // A disappearing old root is normal during navigation. Wait for a
            // fresh root within the same deadline; protected windows fail closed.
            after=shield(true);
            if(!guard.active(epoch,SystemClock.elapsedRealtime()))return;
            if(after!=null&&ControlGuard.windowChanged(beforePackage,beforeWindow,after.getPackageName()==null?null:after.getPackageName().toString(),after.getWindowId())){
                finish(task,"completed",true,"Back window verified: "+beforePackage+"#"+beforeWindow+" -> "+after.getPackageName()+"#"+after.getWindowId(),null);return;
            }
        }catch(Exception error){finish(task,"uncertain",false,"Back accepted; current window protected or unavailable. Verify on your phone",null);return;}
        if(SystemClock.elapsedRealtime()>=deadline){
            String observed=after==null||after.getPackageName()==null?"unavailable":after.getPackageName()+"#"+after.getWindowId();
            finish(task,"uncertain",false,"Back not verified; no retry. Window "+beforePackage+"#"+beforeWindow+" -> "+observed,null);return;
        }
        main.postDelayed(()->verifyBack(task,epoch,beforePackage,beforeWindow,deadline),150);
    }
    private void finish(JSONObject task,String status,boolean verified,String detail,JSONArray apps){
        try{
            JSONObject receipt=new JSONObject().put("task_id",task.getString("task_id")).put("lease",task.getString("lease"))
                .put("status",status).put("verified",verified).put("detail",detail.substring(0,Math.min(240,detail.length())));
            if(apps!=null)receipt.put("apps",apps);pending.set(receipt);message=receipt.getString("detail");
        }catch(JSONException e){stopSession("Invalid task receipt");}
        executing=false;
    }
    private void finishUi(JSONObject task,String status,boolean verified,String detail,String code,JSONObject screen){
        try{
            JSONObject receipt=new JSONObject().put("task_id",task.getString("task_id")).put("lease",task.getString("lease"))
                .put("status",status).put("verified",verified).put("detail",detail.substring(0,Math.min(240,detail.length()))).put("code",code);
            if(screen!=null)receipt.put("screen",screen);pending.set(receipt);message=receipt.getString("detail");
        }catch(JSONException e){stopSession("Invalid UI receipt");}
        executing=false;
    }
}
