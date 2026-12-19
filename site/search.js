const input=document.querySelector('.library input')
const results=document.querySelector('#results')
const index=JSON.parse(document.querySelector('#index').textContent)
function render(){
 const q=input.value.trim().toLowerCase()
 history.replaceState(null,'',location.pathname+(q?'?q='+encodeURIComponent(input.value):''))
 results.replaceChildren()
 if(!q)return
 const matches=index.filter(p=>p.key.includes(q)||p.text.toLowerCase().includes(q))
 matches.sort((a,b)=>Number(b.key.includes(q))-Number(a.key.includes(q)))
 results.textContent=matches.length?matches.length+(matches.length===1?' post':' posts'):'No matching posts'
 for(const p of matches){
  const link=document.createElement('a')
  link.className='entry'
  link.href=p.url
  const box=document.createElement('span')
  box.textContent=p.title
  const i=p.text.toLowerCase().indexOf(q)
  if(i>=0){
   const snippet=document.createElement('span')
   snippet.className='snippet'
   const mark=document.createElement('mark')
   mark.textContent=p.text.slice(i,i+q.length)
   snippet.append((i>30?'…':'')+p.text.slice(Math.max(0,i-30),i),mark,p.text.slice(i+q.length,i+q.length+50)+(i+q.length+50<p.text.length?'…':''))
   box.append(snippet)
  }
  link.append(box)
  results.append(link)
 }
}
input.value=new URLSearchParams(location.search).get('q')||''
input.addEventListener('input',render)
render()
