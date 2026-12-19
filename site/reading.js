(() => {
  const body = document.querySelector('#post > .markdown-body');
  if (!body) return;

  function tool(label, path) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'reader-tool';
    button.title = label;
    button.setAttribute('aria-label', label);
    button.innerHTML = iconSvg(path);
    return button;
  }

  const copyIcon = 'M9 9h11v12H9zM15 6V3H4v12h2';
  const checkIcon = 'M5 12l4 4L19 6';
  for (const pre of body.querySelectorAll('pre:not([hidden])')) {
    const block = document.createElement('div');
    block.className = 'copyable';
    pre.before(block);
    const button = tool('Copy code', copyIcon);
    block.append(pre, button);
    let reset;
    button.onclick = async () => {
      clearTimeout(reset);
      try {
        await navigator.clipboard.writeText(pre.textContent);
        button.title = 'Copied';
        button.innerHTML = iconSvg(checkIcon);
      } catch {
        const range = document.createRange();
        range.selectNodeContents(pre);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        button.title = 'Select Copy';
        button.textContent = 'Copy';
      }
      button.setAttribute('aria-label',button.title);
      button.classList.add('feedback');
      reset = setTimeout(() => {
        button.innerHTML = iconSvg(copyIcon);
        button.title = 'Copy code';
        button.setAttribute('aria-label',button.title);
        button.classList.remove('feedback');
      },1600);
    };
  }

  const photos = [...body.querySelectorAll('a[href] > img')].filter(img =>
    img.parentElement.href === img.src &&
    img.parentElement.origin === location.origin);
  if (!photos.length || !window.HTMLDialogElement) return;

  const viewer = document.createElement('dialog');
  viewer.className = 'photo-viewer';
  viewer.setAttribute('aria-label','Image preview');
  const image = new Image();
  const close = tool('Close','M6 6l12 12M6 18L18 6');
  const zoom = tool('Zoom in','M12 5v14M5 12h14');
  const controls = document.createElement('div');
  controls.append(zoom,close);
  viewer.append(image,controls);
  document.body.append(viewer);
  let scale=1, x=0, y=0, start, trigger;
  const pointers = new Map();
  function paint() {
    const dx=Math.max(0,(image.offsetWidth*scale-viewer.clientWidth)/2);
    const dy=Math.max(0,(image.offsetHeight*scale-viewer.clientHeight)/2);
    x=Math.min(dx,Math.max(-dx,x));
    y=Math.min(dy,Math.max(-dy,y));
    image.style.transform='translate('+x+'px,'+y+'px) scale('+scale+')';
    const label=scale>1?'Reset zoom':'Zoom in';
    if (zoom.title===label) return;
    zoom.title=label;
    zoom.setAttribute('aria-label',zoom.title);
    zoom.innerHTML=iconSvg(scale>1?'M5 12h14':'M12 5v14M5 12h14');
  }
  function toggleZoom() {
    scale=scale>1?1:2.5;
    x=y=0;
    paint();
  }
  for (const photo of photos) {
    const link=photo.parentElement;
    link.setAttribute('aria-haspopup','dialog');
    if (!photo.alt) link.setAttribute('aria-label','Enlarge image');
    link.addEventListener('click',e=>{
      if (e.button || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      e.preventDefault();
      trigger=link;
      scale=1;x=y=0;
      image.alt=photo.alt;
      image.src=link.href;
      viewer.showModal();
      document.documentElement.classList.add('viewing-photo');
      close.focus({preventScroll:true});
      paint();
    });
  }
  image.onload=paint;
  image.draggable=false;
  close.onclick=()=>viewer.close();
  viewer.addEventListener('click',e=>{if(e.target===viewer) viewer.close()});
  viewer.addEventListener('close',()=>{
    pointers.clear();
    document.documentElement.classList.remove('viewing-photo');
    trigger.focus({preventScroll:true});
    image.removeAttribute('src');
  });
  zoom.onclick=toggleZoom;
  image.ondblclick=toggleZoom;
  function gesture() {
    const [a,b=a]=pointers.values();
    if(!a) return null;
    return {x,y,scale,cx:(a.clientX+b.clientX)/2,cy:(a.clientY+b.clientY)/2,
      distance:Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY)};
  }
  image.onpointerdown=e=>{
    image.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,e);
    start=gesture();
  };
  image.onpointermove=e=>{
    if(!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId,e);
    const now=gesture();
    if(start.distance) scale=Math.max(1,Math.min(5,start.scale*now.distance/start.distance));
    const ratio=scale/start.scale;
    x=now.cx-innerWidth/2-(start.cx-innerWidth/2-start.x)*ratio;
    y=now.cy-innerHeight/2-(start.cy-innerHeight/2-start.y)*ratio;
    paint();
  };
  image.onpointercancel=image.onpointerup=e=>{
    pointers.delete(e.pointerId);
    start=gesture();
  };
})();
