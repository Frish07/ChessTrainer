"use strict";
const data=JSON.parse(document.getElementById("data").textContent);
const $=id=>document.getElementById(id);
const pieces=Object.fromEntries([...("PNBRQKpnbrqk")].map((p,i)=>[p,[..."♙♘♗♖♕♔♟♞♝♜♛♚"][i]]));
let index=0;
const offset=data.root_ply;
const at=i=>data.rows.find(r=>r.ply===i+offset);
function render(){
  $("board").replaceChildren();
  let i=0;
  for(const char of data.positions[index].replaceAll("/","")){
    const chars=/[1-8]/.test(char)?Array(Number(char)).fill(""):[char];
    for(const c of chars){
      const sq=document.createElement("div");
      sq.className="square "+((Math.floor(i/8)+i%8)%2?"dark":"light")+(c&&c===c.toUpperCase()?" white":"");
      sq.textContent=pieces[c]||"";$("board").append(sq);i++;
    }
  }
  $("position").textContent=index+" / "+(data.positions.length-1);
  const row=at(index);
  $("detail").textContent=index&&row?row.grade+" · "+row.san+"\n"+row.comment:"Начальная позиция";
  $("alternatives").replaceChildren();
  if(index&&row?.alternatives)for(const l of row.alternatives){
    const p=document.createElement("p");p.textContent=l.san+"  ·  "+(l.mate!==null?"M"+l.mate:(l.cp/100).toFixed(2))+"  ·  d"+l.depth;$("alternatives").append(p);
  }
  for(const b of $("moves").children)b.classList.toggle("active",Number(b.dataset.index)===index);
  $("prev").disabled=index===0;$("next").disabled=index===data.positions.length-1;
}
for(const r of data.rows){
 const b=document.createElement("button");b.dataset.index=r.ply-offset;b.textContent=r.san+" · "+r.grade;
 b.onclick=()=>{index=Number(b.dataset.index);render()};$("moves").append(b);
}
for(const [key,label] of [["white","Белые"],["black","Чёрные"]]){
 const s=data.summary[key];const d=document.createElement("div");
 d.textContent=label+": "+s.moves+" ходов · средняя потеря "+(s.mean_loss===null?"—":(s.mean_loss/100).toFixed(2));
 $("stats").append(d);
 for(const [grade,n] of Object.entries(s.grades)){const p=document.createElement("small");p.textContent=grade+" "+n;$("stats").append(p);}
}
const ctx=$("graph").getContext("2d");ctx.strokeStyle="#537078";ctx.beginPath();ctx.moveTo(0,50);ctx.lineTo(520,50);ctx.stroke();ctx.strokeStyle="#83d8bc";ctx.lineWidth=2;ctx.beginPath();let started=false;
for(const r of data.rows){if(r.white_cp==null){started=false;continue;}const x=(r.ply-offset)/Math.max(1,data.positions.length-1)*520;const y=50-Math.max(-500,Math.min(500,r.white_cp))/10;if(started)ctx.lineTo(x,y);else ctx.moveTo(x,y);started=true;}ctx.stroke();
$("prev").onclick=()=>{index=Math.max(0,index-1);render()};$("next").onclick=()=>{index=Math.min(data.positions.length-1,index+1);render()};
render();
