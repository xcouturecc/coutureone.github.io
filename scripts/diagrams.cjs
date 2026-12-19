// Render only at build time, in an empty context without network access.
const {chromium} = require('playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(0, 'utf8');
(async () => {
  const browser = await chromium.launch({channel: 'chrome'});
  try {
    const result = {};
    for (const mode of ['light','dark']) {
      const page = await browser.newPage({colorScheme:mode, viewport:{width:1280,height:800}});
      await page.route('**/*', route => route.abort());
      await page.addScriptTag({path:path.join(__dirname,'../node_modules/mermaid/dist/mermaid.min.js')});
      result[mode] = await page.evaluate(async ({mode, source}) => {
        const dark = mode === 'dark';
        // Use SVG text, so the output works as an image without HTML or JavaScript.
        mermaid.initialize({
          startOnLoad:false, securityLevel:'strict', htmlLabels:false,
          deterministicIds:true, deterministicIDSeed:'couture',
          theme:dark?'dark':'default', fontFamily:'"PingFang SC", "Noto Sans CJK SC", sans-serif',
          flowchart:{htmlLabels:false, useMaxWidth:false},
          themeVariables:{darkMode:dark, lineColor:dark?'#c9d1d9':'#374151',
                          clusterBkg:dark?'#202932':'#f4f6f8',clusterBorder:dark?'#657483':'#9faeb9'}
        });
        if (!(await mermaid.parse(source,{suppressErrors:true}))) return null;
        const {svg} = await mermaid.render('diagram', source);
        const node = new DOMParser().parseFromString(svg,'image/svg+xml').documentElement;
        if (node.localName !== 'svg' || node.querySelector('script,foreignObject')) throw Error('Unexpected SVG');
        const {width,height} = node.viewBox.baseVal;
        if (!(width>0 && height>0)) throw Error('Missing viewBox');
        // Keep user-defined pastel node fills readable in dark mode.
        if (dark) {
          node.querySelectorAll('.node').forEach(group => {
            const fill = group.querySelector('rect,polygon,path')?.style.fill;
            if (fill && /^rgb\(/.test(fill)) {
              const [r,g,b] = fill.match(/\d+/g).map(Number);
              if (r*.299+g*.587+b*.114>155) group.querySelectorAll('text,tspan').forEach(t=>t.style.setProperty('fill','#202832','important'));
            }
          });
          node.querySelectorAll('path.flowchart-link').forEach(p=>{
            if (p.style.stroke === 'rgb(51, 51, 51)') p.style.setProperty('stroke','#c9d1d9','important');
          });
        }
        return {width:Math.ceil(width),height:Math.ceil(height),svg:new XMLSerializer().serializeToString(node)};
      }, {source,mode});
      await page.close();
      if (!result[mode]) { process.exitCode=2; return; }
    }
    process.stdout.write(JSON.stringify(result));
  } finally { await browser.close(); }
})().catch(e=>{console.error(e.message);process.exitCode=1});
