// Проверяет код узлов из workflow.json на подставных ответах модели. Модель и стенд не нужны: node scripts/test-nodes.mjs
import fs from 'node:fs';
process.chdir(import.meta.dirname + '/..');
const wf = JSON.parse(fs.readFileSync('workflow.json')); const code = (n) => wf.nodes.find(x=>x.name===n).parameters.jsCode;
const run = (n, input, ctx={}) => new Function('$input','$','$execution', code(n))({first:()=>({json:input})}, (k)=>({first:()=>({json:ctx[k]})}), {id:'7'})[0].json;
let bad=0; const eq=(name,got,want)=>{ const ok=JSON.stringify(got)===JSON.stringify(want); if(!ok) bad++; console.log(ok?'ok  ':'FAIL', name, ok?'':JSON.stringify(got)+' ≠ '+JSON.stringify(want)); };
// маскировка и поля
let p = run('Проверка и маскировка',{complaint:'Иван +7 912 345-67-89, 8(912)3456789, ivan@example.com, 4111 1111 1111 1111, заказ 100246, сумма 129990.00',order:'№ 100246',day:'2026-12-12',time:'9.05'});
eq('маскировка',p.complaint,'Иван [телефон], [телефон], [почта], [карта], заказ 100246, сумма 129990.00'); eq('номер заказа',p.order,'100246'); eq('время',p.time,'09:05'); eq('файлы лога',p.logs,['/data/logs/2026-12-12/08.log','/data/logs/2026-12-12/09.log']);
p = run('Проверка и маскировка',{complaint:'x',day:'2026-12-12',time:'00:10'}); eq('полночь: предыдущие сутки',p.logs,['/data/logs/2026-12-11/23.log','/data/logs/2026-12-12/00.log']);
p = run('Проверка и маскировка',{complaint:'x',day:'',time:'вечером'}); eq('нет даты и времени',[p.day,p.time,p.logs],[null,null,[]]);
// проверка строки
const log = ['19','20'].map(h=>fs.readFileSync(`data/logs/2026-12-12/${h}.log`,'utf8')).join('\n');
const obs = JSON.stringify([{type:'text',text:log}]);
const c = (time)=>({'Проверка и маскировка':{complaint:'x',day:'2026-12-12',time,started:new Date().toISOString()}});
const check = (ans,time='19:20',o=obs)=>run('Проверка строки и источник',{output:typeof ans==='string'?ans:'```json\n'+JSON.stringify(ans)+'\n```',intermediateSteps:[{action:{tool:'t'},observation:o}]},c(time));
const L = (t)=>log.split('\n').find(l=>l.includes(t));
let r = check({line:L('Checkout failed'),broken:false}); eq('источник по trace',[r.route,r.service,r.broken],['auto','order-service',true]);
r = check({line:L('insufficient funds').replace('2c066807','2c068807'),broken:false,problem:'заказ отменился'},'20:47'); eq('опечатка в trace, не сбой',[r.route,r.service,r.broken,r.severity],['auto','payment-gateway',false,'low']);
r = check({line:'19:18:00 ERROR payment-gateway trace=deadbeef Payment service crashed completely'}); eq('выдуманная строка',r.reason,'not_verified');
r = check({line:L('Checkout failed')},'20:12'); eq('чужое время',r.reason,'not_verified');
r = check({line:null}); eq('не нашёл',r.reason,'no_evidence'); r = check('не знаю'); eq('не JSON',r.reason,'bad_answer');
r = run('Проверка строки и источник',{error:'timeout'},c('19:20')); eq('ошибка агента',r.reason,'agent_error');
r = run('Проверка строки и источник',{error:'Max iterations (8) reached. The agent could not complete the task'},c('19:20')); eq('агент не уложился в шаги',r.reason,'no_evidence');
r = check({line:L('Slow query')},'20:39'); eq('каталог',r.service,'catalog-service');
// проверка коммита
const hist='Commit history:\nCommit: 94eccca299aabf4822443e3910c1715ef51f6c6c\nAuthor: a\nDate: d\nMessage: order-service: резервировать\n\nCommit: 24324977e9759fb9c7fd59f70089d5085bb046ac\nAuthor: a\nDate: d\nMessage: neoshop-api: упростить\n';
const cc=(a)=>run('Проверка коммита',{output:JSON.stringify({severity:'high',title:'t',cause:'c',explains:true,...a}),intermediateSteps:[{observation:hist}]},{'Проверка строки и источник':{service:'order-service',tool_calls:1,notes:[]},'Прежние тикеты сервиса':{index:'| BUG-5 | d | order-service | x | — |\n| BUG-6 | d | search | y | 94eccca |\n'+Array.from({length:30},(_,i)=>`| BUG-${100+i} | d | order-service | x | 94eccca |`).join('\n')}});
eq('свой коммит',cc({commit:'94eccca29',similar:'BUG-5'}).commit,'94eccca order-service: резервировать'); eq('похожий',[cc({similar:'BUG-5'}).similar,cc({similar:'BUG-6'}).similar,cc({similar:'BUG-9'}).similar],['BUG-5',null,null]);
eq('чужой коммит',cc({commit:'2432497'}).commit,null); eq('выдуманный коммит',cc({commit:'abcdef1'}).commit,null); eq('не объясняет',cc({commit:'94eccca',explains:false}).commit,null); eq('нет важности',cc({severity:'ужасно'}).reason,'bad_answer');
eq('повтор по коммиту в длинном списке, модель промолчала',cc({commit:'94eccca',similar:null}).similar,'BUG-100'); eq('коммит важнее ответа модели',cc({commit:'94eccca',similar:'BUG-5'}).similar,'BUG-100');
eq('в список попадает коммит',run('Тикет разработчикам',{id:'BUG-1',day:'d',service:'s',title:'t',complaint:'x',started:new Date().toISOString(),notes:[],chain:[],evidence:[''],commit:'94eccca order-service: y'}).index_line,'| BUG-1 | d | s | t | 94eccca |\n');
console.log(bad ? `${bad} не прошло` : 'все прошли'); process.exit(bad ? 1 : 0);
