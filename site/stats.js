(() => {
  const get = id => document.getElementById(id);
  const posts = JSON.parse(get('records').textContent);
  const day = 86400000;
  const today = new Date(Date.now()+8*3600000).toISOString().slice(0,10);
  const age = Math.floor((Date.parse(today)-Date.parse(posts[posts.length-1].date))/day)+1;
  if(age>0) get('elapsed').textContent = '，今天是第 '+age.toLocaleString('en-US')+' 天';
  const counts = new Map();
  posts.forEach(p => counts.set(p.date,(counts.get(p.date)||0)+1));
  const year = get('year');
  const panel = get('selection');
  function draw(){
    const y = Number(year.value);
    const dates = posts.filter(p=>p.date.startsWith(year.value));
    get('annual').textContent = dates.length+' 篇 · '+new Set(dates.map(p=>p.date)).size+' 天';
    get('calendar').replaceChildren();
    for(const half of [0,6]){
      const grid = document.createElement('div');
      grid.className='half';
      const start=Date.UTC(y,half,1);
      const offset=(new Date(start).getUTCDay()+6)%7;
      for(let t=start;t<Date.UTC(y,half+6,1);t+=day){
        const d=new Date(t), key=d.toISOString().slice(0,10);
        const n=counts.get(key)||0, pos=offset+(t-start)/day;
        const col=1+Math.floor(pos/7);
        if(d.getUTCDate()===1){
          const label=document.createElement('small');
          label.textContent=(d.getUTCMonth()+1)+'月';
          label.style.gridArea="1 / "+Math.min(25,col)+" / 2 / span 3";
          grid.append(label);
        }
        const cell=document.createElement(n?'button':'i');
        cell.style.gridArea=(2+pos%7)+' / '+col;
        cell.title=key+' · '+n+' 篇';
        if(n){
          cell.setAttribute('aria-label',cell.title);
          cell.dataset.level=Math.min(n,3);
          cell.onclick=()=>select(key);
        }else if(key>today)cell.style.opacity='.35';
        grid.append(cell);
      }
      get('calendar').append(grid);
    }
  }
  function select(key){
    panel.replaceChildren();
    const heading=document.createElement('h3');
    heading.textContent=key.replaceAll('-',' / ');
    const close=document.createElement('button');
    close.textContent='收起';
    close.onclick=()=>{panel.replaceChildren();year.focus()};
    heading.append(close);
    panel.append(heading);
    posts.filter(p=>p.date.startsWith(key)).forEach(p=>{
      const a=document.createElement('a');
      a.href=p.url;a.className='entry';a.textContent=p.title;
      panel.append(a);
    });
    panel.scrollIntoView({block:'nearest'});
  }
  year.onchange=()=>{panel.replaceChildren();draw()};
  document.querySelectorAll('[data-month]').forEach(btn=>btn.onclick=()=>{
    year.value=btn.dataset.month.slice(0,4);draw();select(btn.dataset.month);
  });
  draw();
})();
