//! Estilo Dock: dock (barra de baixo) e a barra de cima (--topo).
use super::*;

impl App {
    pub(crate) fn estilo_dock(&self) -> bool {
        self.cfg.estilo == "dock"
    }

    /// Dock do estilo Dock (a barra de baixo, só com os apps).
    pub(crate) fn dock(&self) -> bool {
        self.estilo_dock() && !topo()
    }

    /// Estilo Dock: cada metade (dock embaixo e barra em cima) fica só com o que é dela.
    /// Isso vale só na memória: no arquivo continua o que você escolheu (ver `salvar_config`).
    pub(crate) fn ajustar_modo(&mut self) {
        let c = &mut self.cfg;
        if topo() {
            c.posicao = "cima".into(); c.flutuante = false; c.altura = c.topo_altura.clamp(24, 40);
            c.orion_na_barra = false; c.botao_iniciar = true; c.alinhamento = "esquerda".into();
            c.mostrar_rotulos = false; c.substituir_barra_windows = false; c.mostrar_area_de_trabalho = false;
            c.menu_posicao = "barra".into();
        } else if c.estilo == "dock" {
            c.posicao = "baixo".into(); c.flutuante = true; c.alinhamento = "centro".into(); c.mostrar_rotulos = false;
            c.mostrar_relogio = false; c.mostrar_bandeja = false; c.mostrar_setinha = false;
            c.mostrar_area_de_trabalho = false; c.menu_tecla_windows = false; c.efeito_vidro = false;
            c.menu_posicao = "centro".into();
        }
    }

    /// Volta para o que está no arquivo e aplica o modo de novo (depois de salvar uma mudança).
    pub(crate) fn recarregar_memoria(&mut self) {
        self.cfg = self.cru.clone();
        self.aplicar_preset();
        self.ajustar_modo();
    }

    /// Estilo Dock: o dock abre a barra de cima (o mesmo programa com --topo) e fecha ela quando o estilo muda.
    pub(crate) fn cuidar_topo(&mut self) {
        if topo() {
            return;
        }
        let quer = self.estilo_dock();
        if let Some(f) = self.filho.as_mut() {
            let morreu = !matches!(f.try_wait(), Ok(None));
            if !quer || morreu {
                let _ = f.kill();
                let _ = f.wait();
                self.filho = None;
            }
        }
        if quer && self.filho.is_none() && self.filho_vezes < 5 {
            use std::os::windows::process::CommandExt;
            if let Ok(exe) = std::env::current_exe() {
                let pid = unsafe { GetCurrentProcessId() };
                let r = std::process::Command::new(exe).arg(&self.cfg_caminho).arg("--topo").arg("--pai").arg(pid.to_string())
                    .creation_flags(0x0800_0000).spawn();
                if let Ok(f) = r {
                    self.filho = Some(f);
                    self.filho_vezes += 1;
                }
            }
        }
    }

}

impl App {
    /// Dock com "ocultar": confere se alguma janela aberta cobre o lugar dele (área de trabalho limpa = dock à vista).
    pub(crate) fn conferir_dock_livre(&mut self) {
        if !(self.dock() && self.cfg.dock_ocultar) {
            return;
        }
        let lay = self.layout_dock();
        let (Some(a), Some(b)) = (lay.first(), lay.last()) else { return };
        let (ox, oy) = self.pos_janela;
        let alt = self.altura();
        let area = RECT { left: ox + a.0 as i32, top: oy + self.extra, right: ox + b.1 as i32, bottom: oy + self.extra + alt + self.margem_dock };
        let livre = !self.janelas.iter().any(|j| unsafe {
            let mut r: RECT = std::mem::zeroed();
            IsIconic(j.hwnd) == 0 && IsWindowVisible(j.hwnd) != 0 && GetWindowRect(j.hwnd, &mut r) != 0
                && r.left < area.right && r.right > area.left && r.top < area.bottom && r.bottom > area.top
        });
        if livre != self.dock_livre {
            self.dock_livre = livre;
            self.pedir_animacao();
        }
    }

    /// Dock: onde cada ícone está agora (centralizado; os vizinhos abrem espaço para quem cresceu).
    pub(crate) fn layout_dock(&self) -> Vec<(f32, f32, f32)> {
        let mut v: Vec<(f32, f32, f32)> = Vec::with_capacity(self.botoes.len());
        let mut total = 0.0;
        for b in &self.botoes {
            let (larg, z) = self.anim.get(&b.chave).map(|a| (a.larg, a.zoom)).unwrap_or(((b.rc.right - b.rc.left) as f32, 1.0));
            v.push((total, total + larg * z, z));
            total += larg * z;
        }
        let mut rc: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetClientRect(self.hwnd, &mut rc) };
        let ini = ((rc.right as f32 - total) / 2.0).round();
        for p in v.iter_mut() {
            p.0 += ini;
            p.1 += ini;
        }
        v
    }
}

impl App {
    /// Dock do estilo Dock: só os ícones num "pílula" centralizada; quem está perto do mouse cresce para cima.
    pub(crate) fn renderizar_dock(&mut self) {
        let mut rc: RECT = unsafe { std::mem::zeroed() };
        unsafe { GetClientRect(self.hwnd, &mut rc) };
        let (larg, alt_j) = (rc.right.max(1), rc.bottom.max(1));
        let mut t = match self.tela.take() {
            Some(t) if t.w == larg && t.h == alt_j => t,
            _ => tela::Tela::nova(larg, alt_j),
        };
        t.limpar();
        let fundo = cor(&self.cfg.cor_fundo, 0x101010);
        let destaque = self.destaque();
        let texto = cor(&self.cfg.cor_texto, 0xffffff);
        let opac = (self.cfg.opacidade as f32 / 255.0).max(0.004);
        let alt = self.altura() as f32;
        let ext = self.extra as f32;
        let desce = self.descida * (alt + self.margem_dock as f32 + self.px(4) as f32);
        let base = self.px(self.cfg.tamanho_icone.clamp(16, 48)) as f32;
        let amp = if self.cfg.mac_ampliar { self.cfg.mac_ampliacao.clamp(1.0, 2.2) } else { 1.0 };
        let lay = self.layout_dock();
        let pad = self.px(6) as f32;
        let meio = larg as f32 / 2.0;
        let (px0, px1) = match (lay.first(), lay.last()) {
            (Some(a), Some(b)) => (a.0 - pad, b.1 + pad),
            _ => (meio - pad, meio + pad),
        };
        let (y0, y1) = (ext + desce, ext + alt + desce);
        let raio = (self.px(self.cfg.cantos_barra.clamp(0, 24)) as f32).min(alt / 2.0);
        if self.descida < 0.999 {
            // sombra macia embaixo da pílula (poucas camadas bem transparentes)
            let s = self.px(10) as f32;
            for k in 1..=5 {
                let f = k as f32 / 5.0;
                t.caixa(px0 - s * f * 0.5, y0 + s * f * 0.2, px1 + s * f * 0.5, y1 + s * f * 0.6, raio + s * f, 0x000000, 0.05 * (1.0 - f) * opac.max(0.5));
            }
            t.caixa(px0, y0, px1, y1, raio, fundo, opac);
            // vidro: a metade de cima um pouco mais clara e um brilho fino na borda de cima
            t.caixa(px0, y0, px1, (y0 + y1) / 2.0, raio, 0xffffff, 0.035);
            if self.cfg.linha_topo {
                t.contorno(px0, y0, px1, y1, raio, misturar(fundo, 0xffffff, 0.22), 0.7);
                t.caixa(px0 + raio, y0 + 1.0, px1 - raio, y0 + 2.0, 0.0, 0xffffff, 0.10);
            }
            if self.mouse_x.is_some() && ext > 0.0 {
                // quase invisível: segura o mouse entre os ícones crescidos (senão ele "cai" no vão e o dock encolhe)
                t.caixa(px0, 0.0, px1, y0, 0.0, fundo, 0.004);
            }
        } else {
            // escondido: uma faixa quase invisível na beirada da tela chama o dock de volta
            t.caixa(px0, alt_j as f32 - self.px(2) as f32, px1, alt_j as f32, 0.0, fundo, 0.004);
        }
        let arrastado = self.arrasto.as_ref().filter(|a| a.ativo).map(|a| (a.chave.clone(), (a.x - a.ofs) as f32));
        let mut orb = None;
        let maior = (base * amp).round() as i32;
        for (i, b) in self.botoes.iter().enumerate() {
            let Some(&(lx0, lx1, z)) = lay.get(i) else { break };
            let a = self.anim.get(&b.chave).copied().unwrap_or(Anim { x: lx0, larg: lx1 - lx0, hover: 0.0, ativo: 0.0, aparecer: 1.0, press: 0.0, zoom: 1.0 });
            let (x0, x1) = match &arrastado {
                Some((k, x)) if *k == b.chave => (*x, *x + (lx1 - lx0)),
                _ => (lx0, lx1),
            };
            let cx = (x0 + x1) / 2.0;
            let some = a.aparecer.clamp(0.0, 1.0);
            let tam = base * z * (1.0 - 0.12 * a.press);
            // a base dos ícones fica parada: eles crescem para cima
            let chao = y0 + (alt + base) / 2.0 + (1.0 - some) * alt * 0.6;
            let cy = chao - tam / 2.0;
            match b.alvo {
                Alvo::Iniciar => {
                    let q = tam * 0.27;
                    let gap = (tam * 0.06).max(1.0);
                    let c = misturar(texto, destaque, a.hover.max(if b.ativo { 1.0 } else { 0.0 }));
                    for (dx, dy) in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)] {
                        let qx = cx - q - gap / 2.0 + dx * (q + gap);
                        let qy = cy - q - gap / 2.0 + dy * (q + gap);
                        t.caixa(qx, qy, qx + q, qy + q, q * 0.22, misturar(c, destaque, dy * 0.4), 1.0);
                    }
                }
                Alvo::Orion => {
                    // fundo redondo, para a bolinha ter o mesmo peso dos ícones dos apps
                    let rf = tam * 0.48;
                    t.caixa(cx - rf, cy - rf, cx + rf, cy + rf, rf, misturar(fundo, 0x000000, 0.45), 0.95);
                    t.contorno(cx - rf, cy - rf, cx + rf, cy + rf, rf, destaque, 0.18 + 0.25 * a.hover);
                    let tam_orb = rf * 2.0;
                    let lado = (tam_orb * 1.08) as i32 + self.px(6);
                    let r = RECT { left: cx as i32 - lado / 2, top: cy as i32 - lado / 2, right: cx as i32 + lado / 2, bottom: cy as i32 + lado / 2 };
                    orb = Some((r, copiar_area(&mut t, &r), cy, tam_orb));
                    self.pintar_orb_tam(&mut t, cx, cy, tam_orb * (1.0 + 0.08 * a.hover));
                }
                Alvo::Janela(_) | Alvo::Fixado(_) => {
                    // parado: ícone no tamanho exato; crescendo: o maior, reduzido (sem gerar um ícone por tamanho)
                    let exato = (tam - base).abs() < 0.5;
                    let pedido = if exato { base as i32 } else { maior };
                    match tela::icone(b.icone, pedido) {
                        Some(img) if exato => t.imagem(&img, pedido, pedido, (cx - base / 2.0).round() as i32, (cy - base / 2.0).round() as i32, some),
                        Some(img) => t.imagem_escalada(&img, pedido, cx - tam / 2.0, cy - tam / 2.0, tam, some),
                        None => t.caixa(cx - tam / 2.0, cy - tam / 2.0, cx + tam / 2.0, cy + tam / 2.0, tam * 0.22, misturar(fundo, texto, 0.25), some),
                    }
                    if b.aberto && arrastado.as_ref().map(|(k, _)| *k != b.chave).unwrap_or(true) {
                        // pontinho de app aberto; em foco vira um tracinho da cor de destaque
                        let r = self.px(2) as f32;
                        let meia = r + self.px(5) as f32 * a.ativo;
                        let py = y1 - self.px(4) as f32;
                        let c = misturar(misturar(texto, fundo, 0.35), destaque, a.ativo);
                        t.caixa(cx - meia, py - r, cx + meia, py + r, r, c, some);
                    }
                    // nome do app acima do ícone, quando o mouse para em cima (como nos docks)
                    if a.hover > 0.05 && !b.rotulo.is_empty() && arrastado.is_none() {
                        let (tw, th) = tela::medir(&b.rotulo, self.fonte);
                        let (pw, ph) = (tw as f32 + self.px(20) as f32, th as f32 + self.px(10) as f32);
                        let by = (cy - tam / 2.0 - self.px(8) as f32 - ph + (1.0 - a.hover) * self.px(4) as f32).max(0.0);
                        let bx = (cx - pw / 2.0).clamp(0.0, larg as f32 - pw);
                        t.caixa(bx, by, bx + pw, by + ph, ph / 2.0, misturar(fundo, 0x000000, 0.25), 0.92 * a.hover);
                        t.contorno(bx, by, bx + pw, by + ph, ph / 2.0, misturar(fundo, 0xffffff, 0.2), 0.8 * a.hover);
                        let rr = RECT { left: bx as i32, top: by as i32, right: (bx + pw) as i32, bottom: (by + ph) as i32 };
                        t.texto(&b.rotulo, self.fonte, rr, 1, texto, a.hover);
                    }
                }
                _ => {}
            }
        }
        self.orb_fundo = orb;
        t.mostrar(self.hwnd, self.pos_janela.0, self.pos_janela.1, 255);
        self.tela = Some(t);
    }
}
