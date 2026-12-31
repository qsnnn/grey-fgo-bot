// Preserve an unsaved group's revision so a concurrent update still conflicts.
export function mergeSnapshot(previous,incoming,selected,dirty){
  if(!previous||!dirty)return incoming;
  const editing=previous.groups.find(g=>g.id===selected);
  return {...incoming,groups:incoming.groups.map(g=>g.id===selected&&editing?editing:g)};
}

export class StateEventDecoder {
  constructor(){this.decoder=new TextDecoder();this.buffer='';}
  push(bytes){
    this.buffer+=this.decoder.decode(bytes,{stream:true});
    const values=[];
    let end;
    while((end=this.buffer.indexOf('\n\n'))!==-1){
      const frame=this.buffer.slice(0,end);this.buffer=this.buffer.slice(end+2);
      const data=frame.split('\n').filter(line=>line.startsWith('data:')).map(line=>line.slice(5).trimStart()).join('\n');
      if(data)values.push(JSON.parse(data));
    }
    return values;
  }
}
