package app.jarvis.companion;

/** Retains a startup failure across status ticks and activity recreation. */
public final class ControlPresentation {
    private String failure="";
    public ControlPresentation(String saved){if(saved!=null)failure=saved;}
    public void starting(){failure="";}
    public void failed(String reason){
        String safe=reason==null||reason.trim().isEmpty()?"Startup unavailable":reason.trim();
        failure=safe.substring(0,Math.min(240,safe.length()));
    }
    public String savedFailure(){return failure;}
    public String render(String serviceStatus){return failure.isEmpty()?serviceStatus:"Last start failed: "+failure+"\n"+serviceStatus;}
}
