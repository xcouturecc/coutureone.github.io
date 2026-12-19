(() => {
  class MermaidRenderer {
    constructor() {
      this.activeFullscreen = null;
      this.bindFullscreenEvents();
      this.renderMermaidDiagrams(document);
      new MutationObserver(() => this.updateTheme(document)).observe(
        document.documentElement, {attributes:true,attributeFilter:['data-theme']});
    }

    updateTheme(root) {
      const dark = document.documentElement.dataset.theme === 'dark';
      for (const source of root.querySelectorAll('.mermaid-diagram picture source')) {
        source.media = dark ? 'all' : 'not all';
      }
    }

    renderMermaidDiagrams(root) {
      this.updateTheme(root);
      for (const graph of root.querySelectorAll('.mermaid-diagram')) {
        const source = graph.nextElementSibling;
        if (!source?.matches('pre[data-diagram-source]')) continue;
        graph.dataset.mermaidSource = source.textContent.trim();
        const panel = this.createDiagramPanel(graph);
        graph.before(panel);
        panel.append(graph);
        this.fitDiagram(graph);
      }
    }

    fitDiagram(graphDiv) {
      const diagram = graphDiv.querySelector('img');
      if (!diagram) return;

      graphDiv.classList.remove('is-wide');
      graphDiv.style.removeProperty('--mermaid-svg-width');
      graphDiv.scrollLeft = graphDiv.scrollTop = 0;
      graphDiv.dataset.scale = '1';

      requestAnimationFrame(() => {
        const svgHeight = diagram.getBoundingClientRect().height;
        if (svgHeight > Math.min(window.innerHeight * 0.72, 760)) {
          graphDiv.classList.add('is-tall');
        } else {
          graphDiv.classList.remove('is-tall');
        }
      });
    }

    createDiagramPanel(graphDiv) {
      const panel = document.createElement('div');
      panel.className = 'mermaid-panel';

      const toolbar = document.createElement('div');
      toolbar.className = 'mermaid-toolbar';
      const fullscreenButton = this.createToolButton('全屏查看', 'M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3', () => this.toggleFullscreen(panel, graphDiv));
      toolbar.append(
        this.createToolButton('放大流程图', 'M12 5v14M5 12h14', () => this.zoomDiagram(graphDiv, 1.18)),
        this.createToolButton('缩小流程图', 'M5 12h14', () => this.zoomDiagram(graphDiv, 1 / 1.18)),
        this.createToolButton('适应宽度', 'M3 4v16M21 4v16M6 12h12m-3-3 3 3-3 3M9 9l-3 3 3 3', () => this.fitDiagram(graphDiv)),
        fullscreenButton,
        this.createToolButton('复制源码', 'M8 7h8M8 11h8M8 15h5M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2', (button) => this.copyDiagramSource(graphDiv, button))
      );

      panel.fullscreenButton = fullscreenButton;
      graphDiv.title = '点击全屏查看';
      graphDiv.setAttribute('role', 'button');
      graphDiv.setAttribute('tabindex', '0');
      graphDiv.addEventListener('click', () => {
        if (!panel.classList.contains('is-fullscreen')) {
          this.openFullscreen(panel, graphDiv);
        }
      });
      graphDiv.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          this.openFullscreen(panel, graphDiv);
        }
      });

      panel.append(toolbar);
      return panel;
    }

    createToolButton(label, path, onClick) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'mermaid-tool';
      button.title = label;
      button.setAttribute('aria-label', label);
      button.innerHTML = iconSvg(path);
      button.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        onClick(button);
      });
      return button;
    }

    zoomDiagram(graphDiv, factor) {
      const currentScale = Number(graphDiv.dataset.scale || '1');
      const isFullscreen = graphDiv.closest('.mermaid-panel.is-fullscreen');
      const maxScale = isFullscreen ? 4 : 2.4;
      const minScale = isFullscreen ? 0.35 : 0.55;
      const nextScale = Math.min(maxScale, Math.max(minScale, currentScale * factor));
      const diagram = graphDiv.querySelector('img');
      const baseWidth = diagram.getBoundingClientRect().width / currentScale;
      graphDiv.dataset.scale = `${nextScale}`;
      graphDiv.classList.add('is-wide');
      const nextWidth = Math.round(baseWidth * nextScale);
      graphDiv.style.setProperty('--mermaid-svg-width', `${nextWidth}px`);
    }

    toggleFullscreen(panel, graphDiv) {
      if (panel.classList.contains('is-fullscreen')) {
        this.closeFullscreen(panel, graphDiv);
      } else {
        this.openFullscreen(panel, graphDiv);
      }
    }

    openFullscreen(panel, graphDiv) {
      if (this.activeFullscreen && this.activeFullscreen.panel !== panel) {
        this.closeFullscreen(this.activeFullscreen.panel, this.activeFullscreen.graphDiv, { skipBrowserExit: true });
      }
      this.movePanelToBody(panel);
      panel.classList.add('is-fullscreen');
      document.body.classList.add('mermaid-fullscreen');
      graphDiv.title = '使用工具栏缩放，按 Esc 退出';
      this.activeFullscreen = { panel, graphDiv };
      this.syncFullscreenButton(panel, true);
      if (panel.requestFullscreen && document.fullscreenElement !== panel) {
        panel.requestFullscreen().catch(() => {});
      }
      requestAnimationFrame(() => this.fitDiagram(graphDiv));
    }

    closeFullscreen(panel, graphDiv, options = {}) {
      panel.classList.remove('is-fullscreen');
      document.body.classList.remove('mermaid-fullscreen');
      graphDiv.title = '点击全屏查看';
      if (this.activeFullscreen && this.activeFullscreen.panel === panel) {
        this.activeFullscreen = null;
      }
      this.syncFullscreenButton(panel, false);
      if (!options.skipBrowserExit && document.fullscreenElement === panel && document.exitFullscreen) {
        document.exitFullscreen().catch(() => {});
      }
      this.restorePanel(panel);
      requestAnimationFrame(() => this.fitDiagram(graphDiv));
    }

    syncFullscreenButton(panel, isFullscreen) {
      if (!panel.fullscreenButton) return;
      const label = isFullscreen ? '退出全屏' : '全屏查看';
      panel.fullscreenButton.title = label;
      panel.fullscreenButton.setAttribute('aria-label', label);
    }

    movePanelToBody(panel) {
      if (panel.fullscreenPlaceholder || panel.parentNode === document.body) return;
      const placeholder = document.createComment('mermaid-fullscreen-placeholder');
      panel.parentNode.insertBefore(placeholder, panel);
      panel.fullscreenPlaceholder = placeholder;
      document.body.appendChild(panel);
    }

    restorePanel(panel) {
      const placeholder = panel.fullscreenPlaceholder;
      if (!placeholder) return;
      if (placeholder.parentNode) {
        placeholder.parentNode.insertBefore(panel, placeholder);
        placeholder.parentNode.removeChild(placeholder);
      }
      panel.fullscreenPlaceholder = null;
    }

    bindFullscreenEvents() {
      document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && this.activeFullscreen) {
          this.closeFullscreen(this.activeFullscreen.panel, this.activeFullscreen.graphDiv);
        }
      });
      document.addEventListener('fullscreenchange', () => {
        if (!document.fullscreenElement && this.activeFullscreen) {
          this.closeFullscreen(this.activeFullscreen.panel, this.activeFullscreen.graphDiv, { skipBrowserExit: true });
        }
      });
    }

    async copyDiagramSource(graphDiv, button) {
      const source = graphDiv.dataset.mermaidSource || '';
      if (!source) return;
      try {
        await navigator.clipboard.writeText(source);
        const oldTitle = button.title;
        button.title = '已复制';
        setTimeout(() => {
          button.title = oldTitle;
        }, 1200);
      } catch (error) {
        button.title = '复制失败';
      }
    }

  }

  new MermaidRenderer();
})();
