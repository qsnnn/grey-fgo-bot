// Durable per-group delivery decisions. Old global receipts belong only to the
// original configured group; a new subscriber must not inherit those receipts.
export async function deliverBiliPost({name,targets,originalGroup,legacyDelivered,states,now,allowed,send,save}){
  // Concurrent group requests share one process. Serialize durable snapshots
  // so simultaneous completions cannot race the atomic ledger rename.
  let saving=Promise.resolve();
  function persist(){
    const snapshot=structuredClone(states);
    const pending=saving.then(()=>save(snapshot));
    saving=pending.catch(()=>{});return pending;
  }
  await Promise.all(targets.map(async group=>{
    const key=group+':'+name;
    if(!states[key]&&group===originalGroup&&legacyDelivered.has(name))states[key]={status:'sent',legacy:true};
    const previous=states[key];
    if(previous?.status==='sent'||previous?.status==='sending'||previous?.status==='uncertain'||previous?.next_attempt>now)return;
    if(!allowed(group))return;
    let sentParts=previous?.sent_parts||0;
    states[key]={status:'sending',attempted_at:now,sent_parts:sentParts};await persist();
    try{
      await send(group,sentParts,async count=>{
        sentParts=count;
        states[key]={status:'sending',attempted_at:now,sent_parts:sentParts};
        await persist();
      });
      states[key]={status:'sent',sent_at:now,sent_parts:sentParts};
    }catch(error){
      const detail=String(error.message||'发送失败');
      // An explicit QQ rejection is safe to retry later. An ambiguous network
      // outcome is held for review rather than potentially duplicating a post.
      const rejected=/QQ OpenAPI HTTP \d{3}/.test(detail);
      states[key]={status:rejected?'failed':'uncertain',attempted_at:now,sent_parts:sentParts,
        next_attempt:rejected?now+3600:null,error:detail.slice(0,200)};
    }
    await persist();
  }));
  return targets.length>0&&targets.every(group=>states[group+':'+name]?.status==='sent');
}
