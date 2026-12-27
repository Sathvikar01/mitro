import { chromium } from "@playwright/test"; import { createServer } from "http"; import { readFileSync } from "fs"; import { stripTypeScriptTypes } from "module";
const js=stripTypeScriptTypes(readFileSync("lib/speech.ts","utf8")).replace(/import .*api";/,'const openAudio=(p)=>fetch(p);');
const mp3=readFileSync(process.argv[2]); 
const server=createServer(async(q,r)=>{ if(q.url==="/"){r.setHeader("content-type","text/html");return r.end("<button>x</button>");} if(q.url==="/s.js"){r.setHeader("content-type","text/javascript");return r.end(js);}
 r.writeHead(200,{"content-type":"audio/mpeg"}); const n=8, size=Math.ceil(mp3.length/n); for(let i=0;i<n;i++){ if(q.url==="/cut"&&i===4) return r.destroy(); r.write(mp3.subarray(i*size,(i+1)*size)); await new Promise(z=>setTimeout(z,250)); } r.end(); }).listen(5599);
const b=await chromium.launch({channel:"msedge",args:["--autoplay-policy=no-user-gesture-required"]}); const p=await b.newPage(); await p.goto("http://localhost:5599/");
for(const u of ["/ok","/cut"]) console.log(u, JSON.stringify(await p.evaluate(async(u)=>{ const {speechOf}=await import("/s.js"); const t=performance.now(); const a=await speechOf(u,"w"); const o={}; const at=()=>Math.round(performance.now()-t);
 const end=new Promise(z=>{a.onended=()=>z("ended");a.onerror=()=>z("error "+a.error?.code);setTimeout(()=>z("open"),20000)}); a.onplaying=()=>o.playing??=at(); await a.play(); o.result=await end; o.at=at(); o.duration=a.duration; o.same=(await speechOf(u,"w"))===a; return o; },u)));
await b.close(); server.close(); process.exit();
