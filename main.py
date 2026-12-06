import json
from time import perf_counter
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from cartridge import carregar_rom
from audio import Audio
from controller import BUTTONS, DEFAULT_KEYS
from ppu import RGB


def criar_janela():
    janela = ctk.CTk()
    janela.title("Emulador NES")
    janela.geometry("512x480")
    janela.configure(fg_color="#101010")

    barra = tk.Menu(janela, tearoff=False)
    janela.configure(menu=barra)

    def adicionar_menu(titulo):
        menu = tk.Menu(barra, tearoff=False)
        barra.add_cascade(label=titulo, menu=menu)
        return menu

    arquivo = adicionar_menu("Arquivo")
    cpu = None
    audio = Audio()
    janela.bind("<Destroy>", lambda event: audio.stop() if event.widget is janela else None, add="+")
    config = Path(__file__).with_name("controles.json")
    teclas = list(DEFAULT_KEYS)
    if config.exists():
        try:
            dados = json.loads(config.read_text(encoding="utf-8"))
            if (isinstance(dados, list) and len(dados) == len(teclas)
                    and all(isinstance(k, str) and k for k in dados)
                    and len(set(dados)) == len(teclas)):
                teclas = dados
        except (OSError, ValueError):
            pass

    def soltar_controles(event=None):
        if cpu:
            for controle in cpu.memory.controllers:
                controle.buttons = 0

    def tecla(event, pressionada):
        nome = event.keysym.lower()
        if cpu and nome in teclas:
            jogador, indice = divmod(teclas.index(nome), 8)
            cpu.memory.controllers[jogador].set_button(indice, pressionada)

    janela.bind("<KeyPress>", lambda event: tecla(event, True))
    janela.bind("<KeyRelease>", lambda event: tecla(event, False))
    janela.bind("<FocusOut>", soltar_controles)
    rodando = tk.BooleanVar(value=False)
    depurar_tiles = tk.BooleanVar(value=False)
    tela = tk.Label(janela, bg="#101010", borderwidth=0)
    tela.pack(fill="both", expand=True)
    tarefa = None
    proximo_quadro = 0
    ultima_imagem = None

    def desenhar():
        nonlocal ultima_imagem
        if cpu is None:
            return
        ppu = cpu.memory.ppu
        pixels = bytes(ppu.patterns() if depurar_tiles.get() else ppu.framebuffer)
        altura = len(pixels) // 256
        escala = max(1, min(tela.winfo_width() // 256, tela.winfo_height() // altura))
        if ultima_imagem == (pixels, escala):
            return
        ultima_imagem = pixels, escala
        canais = [pixels.translate(RGB[i::3] + bytes(192)) for i in range(3)]
        rgb = bytearray(len(pixels) * 3)
        for i, canal in enumerate(canais):
            rgb[i::3] = canal
        imagem = tk.PhotoImage(data=f"P6\n256 {altura}\n255\n".encode() + rgb, format="PPM")
        tela.imagem = imagem if escala == 1 else imagem.zoom(escala)
        tela.configure(image=tela.imagem)

    tela.bind("<Configure>", lambda event: desenhar())

    def executar_quadro():
        nonlocal tarefa, proximo_quadro
        tarefa = None
        if cpu is None or not rodando.get():
            return
        try:
            cpu.run_frame()
        except ValueError as erro:
            rodando.set(False)
            alternar_execucao()
            mostrar_cpu(str(erro))
            return
        if audio.error:
            erro = audio.error
            audio.error = None
            messagebox.showwarning("Som indisponível", str(erro), parent=janela)
        desenhar()
        agora = perf_counter()
        proximo_quadro = max(agora, proximo_quadro + 1 / 60.1)
        atraso = round((proximo_quadro - agora) * 1000)
        tarefa = janela.after(atraso, executar_quadro) if atraso else janela.after_idle(executar_quadro)

    def alternar_execucao():
        nonlocal tarefa, proximo_quadro
        if tarefa is not None:
            janela.after_cancel(tarefa)
            tarefa = None
        if rodando.get():
            try:
                audio.start(cpu.memory.apu)
            except OSError as erro:
                messagebox.showwarning("Som indisponível", str(erro), parent=janela)
            leitura.pack_forget()
            proximo_quadro = perf_counter()
            executar_quadro()
        else:
            audio.stop()
            leitura.pack(side="bottom")
    caminho_log = Path(__file__).with_name("nestest.log")
    painel = tk.StringVar()
    leitura = tk.Label(janela, textvariable=painel, bg="#101010", fg="white",
                       justify="left", font=("Consolas", 11))

    def mostrar_cpu(instrucao):
        painel.set(f"{instrucao}\nPC {cpu.pc:04X}   SP {cpu.sp:02X}\n"
                   f"A {cpu.a:02X}   X {cpu.x:02X}   Y {cpu.y:02X}   P {cpu.status:02X}")

    def avancar(event=None):
        if cpu is None or rodando.get():
            return
        try:
            with caminho_log.open("a", encoding="utf-8", newline="\n", buffering=1) as log:
                mostrar_cpu(cpu.step(log))
            desenhar()
        except (OSError, ValueError) as erro:
            mostrar_cpu(str(erro))

    def abrir_rom():
        nonlocal cpu
        caminho = filedialog.askopenfilename(
            parent=janela, title="Abrir ROM de NES",
            filetypes=[("ROM de NES", "*.nes"), ("Todos os arquivos", "*.*")],
        )
        if not caminho:
            return
        try:
            nova_cpu = carregar_rom(caminho)
            caminho_log.write_text("", encoding="utf-8")
            cpu = nova_cpu
        except (OSError, ValueError) as erro:
            messagebox.showerror("Erro ao abrir ROM", str(erro), parent=janela)
            return
        janela.title(f"Emulador NES — {Path(caminho).name}")
        rodando.set(False)
        alternar_execucao()
        mostrar_cpu("ROM pronta · F7 para avançar")
        leitura.pack(padx=8, pady=8, anchor="nw")
        arquivo.entryconfigure("Executar instrução", state=tk.NORMAL)
        arquivo.entryconfigure("Executar continuamente", state=tk.NORMAL)
        desenhar()

    arquivo.add_command(label="Abrir ROM…", command=abrir_rom)
    arquivo.add_command(label="Executar instrução", accelerator="F7",
                        command=avancar, state=tk.DISABLED)
    janela.bind("<F7>", avancar)
    arquivo.add_checkbutton(label="Executar continuamente", variable=rodando,
                            command=alternar_execucao, state=tk.DISABLED)
    arquivo.add_separator()
    arquivo.add_command(label="Sair", command=janela.destroy)

    video = adicionar_menu("Vídeo")
    video.add_checkbutton(label="Exibir tiles da CHR", variable=depurar_tiles, command=desenhar)
    video.add_separator()
    for escala in (1, 2, 3):
        tamanho = f"{256 * escala}x{240 * escala}"
        video.add_command(
            label=f"Tamanho {escala}×",
            command=lambda tamanho=tamanho: janela.geometry(tamanho),
        )

    som = adicionar_menu("Som")
    volume = tk.IntVar(value=35)
    mudo = tk.BooleanVar(value=False)

    def ajustar_volume(*args):
        audio.volume = 0 if mudo.get() else volume.get() / 100

    def abrir_volume():
        dialogo = tk.Toplevel(janela)
        dialogo.title("Volume")
        dialogo.transient(janela)
        dialogo.resizable(False, False)
        tk.Scale(dialogo, from_=0, to=100, orient="horizontal", length=240,
                 variable=volume, label="Volume (%)").pack(padx=16, pady=10)
        ttk.Checkbutton(dialogo, text="Sem som", variable=mudo).pack(pady=(0, 12))

    volume.trace_add("write", ajustar_volume)
    mudo.trace_add("write", ajustar_volume)
    som.add_command(label="Volume…", command=abrir_volume)
    som.add_checkbutton(label="Sem som", variable=mudo)

    opcoes = adicionar_menu("Opções")
    def configurar_controles():
        soltar_controles()
        dialogo = tk.Toplevel(janela)
        dialogo.title("Configurar controles")
        dialogo.transient(janela)
        dialogo.resizable(False, False)
        dialogo.grab_set()
        dialogo.focus_set()
        escolhas = teclas.copy()
        botoes = []
        alvo = None
        aviso = tk.StringVar(value="Clique em um botão e pressione a nova tecla.")
        nomes = {"return": "Enter", "shift_r": "Shift direito", "shift_l": "Shift esquerdo",
                 "up": "↑", "down": "↓", "left": "←", "right": "→", "space": "Espaço"}

        def atualizar():
            for botao, nome in zip(botoes, escolhas):
                botao.configure(text=nomes.get(nome, nome.upper()))

        def escolher(indice):
            nonlocal alvo
            alvo = indice
            atualizar()
            botoes[indice].configure(text="Pressione…")
            aviso.set("Pressione uma tecla ou Esc para cancelar.")
            dialogo.focus_set()

        def capturar(event):
            nonlocal alvo
            if alvo is None:
                return
            nome = event.keysym.lower()
            if nome != "escape":
                if nome in ("f7", "??", "tab") or (nome in escolhas and escolhas[alvo] != nome):
                    aviso.set("Tecla reservada ou em uso. Escolha outra.")
                    return "break"
                escolhas[alvo] = nome
            alvo = None
            atualizar()
            aviso.set("Clique em Salvar para aplicar as alterações.")
            return "break"

        def salvar():
            try:
                config.write_text(json.dumps(escolhas), encoding="utf-8")
            except OSError as erro:
                messagebox.showerror("Erro ao salvar controles", str(erro), parent=dialogo)
                return
            teclas[:] = escolhas
            dialogo.destroy()

        for linha, nome in enumerate(BUTTONS, 1):
            ttk.Label(dialogo, text=nome).grid(row=linha, column=0, padx=12, sticky="w")
        for jogador in range(2):
            ttk.Label(dialogo, text=f"Jogador {jogador + 1}").grid(row=0, column=jogador + 1, pady=10)
            for linha in range(8):
                indice = jogador * 8 + linha
                botao = ttk.Button(dialogo, width=16, command=lambda i=indice: escolher(i))
                botao.grid(row=linha + 1, column=jogador + 1, padx=6, pady=2)
                botoes.append(botao)
        atualizar()
        dialogo.bind("<KeyPress>", capturar)
        ttk.Label(dialogo, textvariable=aviso).grid(row=9, columnspan=3, pady=10)
        ttk.Button(dialogo, text="Cancelar", command=dialogo.destroy).grid(row=10, column=1, pady=8)
        ttk.Button(dialogo, text="Salvar", command=salvar).grid(row=10, column=2, pady=8)

    opcoes.add_command(label="Configurar controles…", command=configurar_controles)

    ajuda = adicionar_menu("Ajuda")
    ajuda.add_command(
        label="Sobre o emulador",
        command=lambda: messagebox.showinfo(
            "Sobre o emulador",
            "Emulador de NES em desenvolvimento, feito em Python com CustomTkinter.",
            parent=janela,
        ),
    )
    return janela


if __name__ == "__main__":
    criar_janela().mainloop()
