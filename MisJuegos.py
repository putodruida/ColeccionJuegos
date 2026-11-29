import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import requests
from PIL import Image, ImageTk
from io import BytesIO
import threading
import os
import sys
import hashlib
import shutil
import zipfile

# --- CONFIGURACIÓN DE RUTAS Y BASE DE DATOS PORTÁTIL ---
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(BASE_DIR, "juegos_coleccion.db")
CARATULAS_DIR = os.path.join(BASE_DIR, "caratulas")
TICKETS_DIR = os.path.join(BASE_DIR, "tickets")
os.makedirs(CARATULAS_DIR, exist_ok=True)
os.makedirs(TICKETS_DIR, exist_ok=True)

# Listas ordenadas obligatorias
LISTA_PLATAFORMAS = [
    "XBOX", "XBOX 360", "XBOX ONE", "XBOX SERIES", "PC",
    "PS1", "PS2", "PS3", "PS4", "PS5", "PSP",
    "SNES", "GAME CUBE", "Wii", "Switch", "Switch 2",
    "Game Boy", "Game Boy Color", "GameBoy Advance", "DS", "3DS", "Other"
]

LISTA_EDICIONES = [
    "Ed. Coleccionista",
    "Ed. Especial",
    "Ed. Estándar",
    "Solo Cartucho",
    "Solo Steelbook"
]

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS juegos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT,
            plataforma TEXT,
            edicion TEXT,
            codigo TEXT,
            codigo_barras TEXT,
            tienda_ticket TEXT,
            ticket_archivo TEXT,
            completo INTEGER,
            precio INTEGER,
            imagen_url TEXT
        )
    ''')
    conn.commit()
    conn.close()

def actualizar_estructura_db():
    """Añade columnas nuevas si la base de datos es antigua y no las tiene"""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("ALTER TABLE juegos ADD COLUMN codigo_barras TEXT")
        conn.commit()
        conn.close()
    except Exception:
        pass

    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("ALTER TABLE juegos ADD COLUMN ticket_archivo TEXT")
        conn.commit()
        conn.close()
    except Exception:
        pass

def guardar_archivo_local(ruta_origen, carpeta_destino):
    """Copia un archivo seleccionado localmente a una carpeta específica de forma portable"""
    if not ruta_origen or not os.path.exists(ruta_origen):
        return ""
    try:
        ext = os.path.splitext(ruta_origen)[1].lower()
        with open(ruta_origen, "rb") as f:
            contenido = f.read()
        
        nombre_hash = hashlib.md5(contenido).hexdigest() + ext
        ruta_local = os.path.join(carpeta_destino, nombre_hash)
        
        shutil.copyfile(ruta_origen, ruta_local)
        return os.path.relpath(ruta_local, BASE_DIR)
    except Exception:
        return ""

def guardar_imagen_desde_archivo(ruta_origen):
    return guardar_archivo_local(ruta_origen, CARATULAS_DIR)

def guardar_ticket_desde_archivo(ruta_origen):
    return guardar_archivo_local(ruta_origen, TICKETS_DIR)

def descargar_y_guardar_imagen(url):
    """Descarga la carátula desde internet y la almacena localmente de forma permanente"""
    if not url:
        return ""
    if not url.startswith("http"):
        return url
    try:
        resp = requests.get(url, timeout=6)
        if resp.status_code == 200:
            ext = ".jpg"
            if ".png" in url.lower():
                ext = ".png"
            nombre_hash = hashlib.md5(url.encode()).hexdigest() + ext
            ruta_local = os.path.join(CARATULAS_DIR, nombre_hash)
            
            with open(ruta_local, "wb") as f:
                f.write(resp.content)
            
            return os.path.relpath(ruta_local, BASE_DIR)
    except Exception:
        pass
    return url

def eliminar_archivo_antiguo_si_procede(archivo_ruta, columna_sql):
    """Elimina un archivo del disco si existe y ya no se usa en ningún otro registro"""
    if not archivo_ruta:
        return
    
    ruta_absoluta = archivo_ruta
    if not os.path.isabs(archivo_ruta):
        ruta_absoluta = os.path.join(BASE_DIR, archivo_ruta)
    
    if os.path.exists(ruta_absoluta):
        try:
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute(f"SELECT COUNT(*) FROM juegos WHERE {columna_sql} = ?", (archivo_ruta,))
            count = c.fetchone()[0]
            conn.close()
            
            if count <= 1:
                os.remove(ruta_absoluta)
        except Exception:
            pass

# --- APLICACIÓN PRINCIPAL ---
class ColeccionJuegosApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Colección de Juegos")
        self.root.geometry("1200x740")
        self.root.configure(bg="#1e1e2e")
        
        init_db()
        actualizar_estructura_db()

        self.imagenes_cache = []
        self.plataforma_activa = "TODAS"
        
        self.crear_interfaz()
        self.cargar_plataformas_y_juegos()

    def forzar_ventana_al_frente(self, top):
        top.lift()
        top.attributes("-topmost", True)
        top.after(100, lambda: top.attributes("-topmost", False))
        top.focus_force()

    def _on_mouse_wheel(self, event):
        try:
            if sys.platform == "darwin":
                self.canvas.yview_scroll(int(-1 * event.delta), "units")
            else:
                self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    def exportar_datos(self):
        """Comprime la base de datos, carátulas y tickets en un único archivo ZIP"""
        archivo_destino = filedialog.asksaveasfilename(
            defaultextension=".zip",
            filetypes=[("Archivo ZIP de Respaldo", "*.zip")],
            title="Guardar copia de seguridad"
        )
        if not archivo_destino:
            return

        try:
            with zipfile.ZipFile(archivo_destino, 'w', zipfile.ZIP_DEFLATED) as zipf:
                if os.path.exists(DB_FILE):
                    zipf.write(DB_FILE, os.path.basename(DB_FILE))
                
                # Añadir carpetas enteras si existen
                for carpeta in [CARATULAS_DIR, TICKETS_DIR]:
                    if os.path.exists(carpeta):
                        for root_dir, dirs, files in os.walk(carpeta):
                            for file in files:
                                ruta_abs = os.path.join(root_dir, file)
                                ruta_relativa = os.path.relpath(ruta_abs, BASE_DIR)
                                zipf.write(ruta_abs, ruta_relativa)
                            
            messagebox.showinfo("Copia de seguridad", "¡Datos exportados con éxito!\nYa tienes tu archivo de respaldo listo.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo exportar la copia de seguridad:\n{e}")

    def importar_datos(self):
        """Restaura la base de datos, carátulas y tickets desde un archivo ZIP de respaldo"""
        archivo_origen = filedialog.askopenfilename(
            filetypes=[("Archivo ZIP de Respaldo", "*.zip")],
            title="Seleccionar copia de seguridad para importar"
        )
        if not archivo_origen:
            return

        if not messagebox.askyesno("Confirmar importación", "¡Atención!\nImportar una copia de seguridad sobrescribirá los datos actuales de juegos, carátulas y tickets.\n¿Deseas continuar?"):
            return

        try:
            with zipfile.ZipFile(archivo_origen, 'r') as zipf:
                zipf.extractall(BASE_DIR)
                
            actualizar_estructura_db()
            messagebox.showinfo("Importación completada", "¡Los datos se han importado correctamente!")
            self.cargar_plataformas_y_juegos()
        except Exception as e:
            messagebox.showerror("Error", f"El archivo seleccionado no es válido o está dañado:\n{e}")

    def crear_interfaz(self):
        # 1. BARRA SUPERIOR
        top_frame = tk.Frame(self.root, bg="#282a36", pady=12, padx=15)
        top_frame.pack(fill="x")

        btn_agregar_container = tk.Frame(top_frame, bg="#50fa7b", cursor="hand2")
        btn_agregar_container.pack(side="left")
        lbl_btn_agregar = tk.Label(btn_agregar_container, text="+ Añadir Juego", bg="#50fa7b", fg="#282a36",
                                   font=("Helvetica", 11, "bold"), padx=12, pady=6, cursor="hand2")
        lbl_btn_agregar.pack()
        lbl_btn_agregar.bind("<Button-1>", lambda e: self.dialogo_agregar_juego())
        lbl_btn_agregar.bind("<Enter>", lambda e: btn_agregar_container.configure(bg="#69ff94"))
        lbl_btn_agregar.bind("<Leave>", lambda e: btn_agregar_container.configure(bg="#50fa7b"))

        self.lbl_total_juegos = tk.Label(top_frame, text="Juegos Totales: 0", font=("Helvetica", 11, "bold"), bg="#282a36", fg="#f8f8f2")
        self.lbl_total_juegos.pack(side="left", expand=True)

        search_right_frame = tk.Frame(top_frame, bg="#282a36")
        search_right_frame.pack(side="right")
        
        tk.Label(search_right_frame, text="🔍 Buscar (texto o código de barras):", font=("Helvetica", 11), bg="#282a36", fg="#bd93f9").pack(side="left", padx=(10, 5))
        self.entry_buscar = tk.Entry(search_right_frame, font=("Helvetica", 11), width=20, bg="#44475a", fg="white", insertbackground="white", relief="flat")
        self.entry_buscar.pack(side="left", ipady=3)
        self.entry_buscar.bind("<KeyRelease>", self.on_buscar_keyrelease)

        # 2. CONTENEDOR DE PLATAFORMAS
        self.nav_frame = tk.Frame(self.root, bg="#21222c", height=45, padx=15)
        self.nav_frame.pack(fill="x")

        # 3. BARRA INFERIOR
        self.footer_frame = tk.Frame(self.root, bg="#282a36", height=45, padx=15, pady=6)
        self.footer_frame.pack(side="bottom", fill="x")

        self.footer_left_frame = tk.Frame(self.footer_frame, bg="#282a36")
        self.footer_left_frame.pack(side="left", fill="x", expand=True)

        footer_right_frame = tk.Frame(self.footer_frame, bg="#282a36")
        footer_right_frame.pack(side="right")

        btn_exp_container = tk.Frame(footer_right_frame, bg="#8be9fd", cursor="hand2")
        btn_exp_container.pack(side="left", padx=4)
        lbl_exp = tk.Label(btn_exp_container, text="📥 Exportar Respaldo", bg="#8be9fd", fg="#282a36",
                           font=("Helvetica", 9, "bold"), padx=10, pady=4, cursor="hand2")
        lbl_exp.pack()
        lbl_exp.bind("<Button-1>", lambda e: self.exportar_datos())
        lbl_exp.bind("<Enter>", lambda e: btn_exp_container.configure(bg="#9effff"))
        lbl_exp.bind("<Leave>", lambda e: btn_exp_container.configure(bg="#8be9fd"))

        btn_imp_container = tk.Frame(footer_right_frame, bg="#ffb86c", cursor="hand2")
        btn_imp_container.pack(side="left", padx=4)
        lbl_imp = tk.Label(btn_imp_container, text="📤 Importar Respaldo", bg="#ffb86c", fg="#282a36",
                           font=("Helvetica", 9, "bold"), padx=10, pady=4, cursor="hand2")
        lbl_imp.pack()
        lbl_imp.bind("<Button-1>", lambda e: self.importar_datos())
        lbl_imp.bind("<Enter>", lambda e: btn_imp_container.configure(bg="#ffcb8b"))
        lbl_imp.bind("<Leave>", lambda e: btn_imp_container.configure(bg="#ffb86c"))

        # 4. ÁREA PRINCIPAL CON SCROLL
        main_container = tk.Frame(self.root, bg="#1e1e2e")
        main_container.pack(fill="both", expand=True, padx=15, pady=15)

        self.canvas = tk.Canvas(main_container, bg="#1e1e2e", highlightthickness=0)
        scrollbar = ttk.Scrollbar(main_container, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg="#1e1e2e")

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)

    def actualizar_contadores_globales(self):
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        
        c.execute("SELECT COUNT(*) FROM juegos WHERE edicion != 'Solo Steelbook'")
        total_val = c.fetchone()[0]
        self.lbl_total_juegos.config(text=f"Juegos Totales: {total_val}")

        c.execute("SELECT plataforma, COUNT(*) FROM juegos WHERE plataforma IS NOT NULL AND plataforma != '' GROUP BY plataforma")
        conteo_dict = {row[0]: row[1] for row in c.fetchall()}

        c.execute("SELECT COUNT(*) FROM juegos WHERE edicion = 'Solo Steelbook'")
        count_steel = c.fetchone()[0]
        if count_steel > 0:
            conteo_dict["Steelbook"] = count_steel

        conn.close()

        conteo_plats = sorted(conteo_dict.items(), key=lambda x: x[0])

        for widget in self.footer_left_frame.winfo_children():
            widget.destroy()

        tk.Label(self.footer_left_frame, text="Resumen:", font=("Helvetica", 9, "bold"), bg="#282a36", fg="#6272a4").pack(side="left", padx=(0, 10))

        if not conteo_plats:
            tk.Label(self.footer_left_frame, text="Sin juegos registrados", font=("Helvetica", 9), bg="#282a36", fg="#6272a4").pack(side="left")
            return

        for plat, count in conteo_plats:
            badge_text = f"{plat}: {count}"
            lbl_badge = tk.Label(self.footer_left_frame, text=badge_text, font=("Helvetica", 8, "bold"), bg="#44475a", fg="#f8f8f2", padx=8, pady=3)
            lbl_badge.pack(side="left", padx=4)

    def on_buscar_keyrelease(self, event):
        texto = self.entry_buscar.get().strip()
        if texto.isdigit() or len(texto) >= 3 or len(texto) == 0:
            self.cargar_juegos(texto)

    def actualizar_pestanas_plataformas(self):
        for widget in self.nav_frame.winfo_children():
            widget.destroy()

        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT DISTINCT plataforma FROM juegos WHERE plataforma IS NOT NULL AND plataforma != ''")
        plats = [row[0] for row in c.fetchall()]
        
        c.execute("SELECT COUNT(*) FROM juegos WHERE edicion = 'Solo Steelbook'")
        has_steel = c.fetchone()[0] > 0
        conn.close()

        todas_plats = ["TODAS"] + sorted([p for p in plats if p != "TODAS"])
        if has_steel:
            todas_plats.append("Steelbook")

        tk.Label(self.nav_frame, text="Consola:", font=("Helvetica", 10, "bold"), bg="#21222c", fg="#6272a4").pack(side="left", padx=(0, 10))

        for plat in todas_plats:
            is_active = (self.plataforma_activa == plat)
            bg_color = "#bd93f9" if is_active else "#44475a"
            fg_color = "#282a36" if is_active else "#f8f8f2"
            
            lbl_tab = tk.Label(self.nav_frame, text=plat.upper(), bg=bg_color, fg=fg_color,
                               font=("Helvetica", 9, "bold"), padx=12, pady=6, cursor="hand2")
            lbl_tab.bind("<Button-1>", lambda e, p=plat: self.cambiar_plataforma(p))
            lbl_tab.pack(side="left", padx=4, pady=6)

    def cambiar_plataforma(self, plataforma):
        self.plataforma_activa = plataforma
        self.actualizar_pestanas_plataformas()
        self.entry_buscar.delete(0, tk.END)
        self.cargar_juegos()

    def configurar_comportamiento_edicion(self, combo_ed, combo_plat, entry_codigo, entry_barras, chk_completo, completo_var):
        def al_cambiar_edicion(event=None):
            edicion_actual = combo_ed.get()
            if edicion_actual == "Solo Steelbook":
                completo_var.set(0)
                chk_completo.config(state="disabled")
                combo_plat.set("")
                combo_plat.config(state="disabled")
                entry_codigo.delete(0, tk.END)
                entry_codigo.config(state="disabled", bg="#383a59")
                entry_barras.delete(0, tk.END)
                entry_barras.config(state="disabled", bg="#383a59")
            elif edicion_actual == "Solo Cartucho":
                completo_var.set(0)
                chk_completo.config(state="disabled")
                combo_plat.config(state="readonly")
                entry_codigo.config(state="normal", bg="#44475a")
                entry_barras.config(state="normal", bg="#44475a")
            else:
                chk_completo.config(state="normal")
                completo_var.set(1)
                combo_plat.config(state="readonly")
                entry_codigo.config(state="normal", bg="#44475a")
                entry_barras.config(state="normal", bg="#44475a")
        
        combo_ed.bind("<<ComboboxSelected>>", al_cambiar_edicion)
        al_cambiar_edicion()

    def descargar_copia_ticket(self, ticket_archivo):
        """Permite al usuario descargar una copia del archivo de ticket guardado"""
        if not ticket_archivo:
            return
        
        ruta_abs = ticket_archivo
        if not os.path.isabs(ticket_archivo):
            ruta_abs = os.path.join(BASE_DIR, ticket_archivo)
            
        if not os.path.exists(ruta_abs):
            messagebox.showerror("Error", "El archivo de ticket no se encuentra en el disco.")
            return
            
        ext_original = os.path.splitext(ticket_archivo)[1]
        destino = filedialog.asksaveasfilename(
            defaultextension=ext_original,
            filetypes=[("Archivo de Ticket", f"*{ext_original}"), ("Todos los archivos", "*.*")],
            title="Guardar copia del ticket"
        )
        if destino:
            try:
                shutil.copyfile(ruta_abs, destino)
                messagebox.showinfo("Descarga completa", "¡Copia del ticket guardada con éxito!")
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo guardar el archivo:\n{e}")

    def dialogo_ver_juego(self, juego_id):
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url FROM juegos WHERE id = ?", (juego_id,))
        row = c.fetchone()
        conn.close()

        if not row:
            return

        titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url = row

        top = tk.Toplevel(self.root)
        top.title(f"Detalles: {titulo}")
        top.resizable(False, False)
        top.configure(bg="#282a36")
        top.grab_set()
        self.forzar_ventana_al_frente(top)
        
        top.bind("<Escape>", lambda e: top.destroy())

        main_box = tk.Frame(top, bg="#282a36", padx=15, pady=10)
        main_box.pack(fill="both", expand=True)

        lbl_img = tk.Label(main_box, bg="#1e1e2e", width=200, height=200)
        lbl_img.pack(pady=(0, 6))
        
        def cargar_img_grande():
            try:
                img = None
                if imagen_url:
                    ruta_abs = imagen_url
                    if not os.path.isabs(imagen_url):
                        ruta_abs = os.path.join(BASE_DIR, imagen_url)
                    if os.path.exists(ruta_abs):
                        img = Image.open(ruta_abs)
                    elif imagen_url.startswith("http"):
                        resp = requests.get(imagen_url, timeout=5)
                        img = Image.open(BytesIO(resp.content))
                if img is None:
                    raise ValueError()
            except:
                img = Image.new("RGB", (200, 200), color="#44475a")
            
            img.thumbnail((200, 200))
            photo = ImageTk.PhotoImage(img)
            self.imagenes_cache.append(photo)
            top.after(0, lambda: lbl_img.config(image=photo, width=200, height=200))

        threading.Thread(target=cargar_img_grande, daemon=True).start()

        tk.Label(main_box, text=titulo, font=("Helvetica", 12, "bold"), bg="#282a36", fg="#f8f8f2", wraplength=350, justify="center").pack(pady=1)
        
        plat_txt = plataforma if plataforma else "N/A"
        tk.Label(main_box, text=f"Plataforma: {plat_txt}", font=("Helvetica", 9), bg="#282a36", fg="#bd93f9").pack(pady=0)
        tk.Label(main_box, text=f"Edición: {edicion}", font=("Helvetica", 9), bg="#282a36", fg="#bd93f9").pack(pady=0)
        
        if codigo:
            tk.Label(main_box, text=f"Código de juego: {codigo}", font=("Helvetica", 9), bg="#282a36", fg="#8be9fd").pack(pady=0)
        
        if codigo_barras:
            tk.Label(main_box, text=f"Código de barras: {codigo_barras}", font=("Helvetica", 9), bg="#282a36", fg="#8be9fd").pack(pady=0)
        
        if tienda_ticket:
            tk.Label(main_box, text=f"Tienda / Ticket: {tienda_ticket}", font=("Helvetica", 9), bg="#282a36", fg="#50fa7b", wraplength=350).pack(pady=0)

        # Botón para descargar el ticket adjunto si existe
        if ticket_archivo:
            ticket_btn_container = tk.Frame(main_box, bg="#8be9fd", cursor="hand2")
            ticket_btn_container.pack(pady=4)
            lbl_ticket_descarga = tk.Label(ticket_btn_container, text="📥 Descargar Copia de Ticket", bg="#8be9fd", fg="#282a36",
                                           font=("Helvetica", 8, "bold"), padx=10, pady=4, cursor="hand2")
            lbl_ticket_descarga.pack()
            for w in (ticket_btn_container, lbl_ticket_descarga):
                w.bind("<Button-1>", lambda e: self.descargar_copia_ticket(ticket_archivo))
                w.bind("<Enter>", lambda e: ticket_btn_container.configure(bg="#9effff"))
                w.bind("<Leave>", lambda e: ticket_btn_container.configure(bg="#8be9fd"))

        if edicion == "Solo Steelbook":
            estado_txt = "📦 Solo Steelbook"
            col_st = "#ff79c6"
        elif edicion == "Solo Cartucho":
            estado_txt = "💾 Solo Cartucho"
            col_st = "#ffb86c"
        else:
            estado_txt = "✅ Completo (CIB)" if completo else "⚠️ Incompleto"
            col_st = "#50fa7b" if completo else "#ffb86c"

        tk.Label(main_box, text=f"Estado: {estado_txt}", font=("Helvetica", 9, "bold"), bg="#282a36", fg=col_st).pack(pady=1)
        tk.Label(main_box, text=f"Precio Pagado: {precio} €", font=("Helvetica", 9, "bold"), bg="#282a36", fg="#f8f8f2").pack(pady=1)

        cerrar_container = tk.Frame(main_box, bg="#f8f8f2", cursor="hand2")
        cerrar_container.pack(pady=(6, 0))
        lbl_cerrar = tk.Label(cerrar_container, text="Cerrar", bg="#f8f8f2", fg="#282a36",
                              font=("Helvetica", 9, "bold"), padx=12, pady=3, cursor="hand2")
        lbl_cerrar.pack()
        
        for w in (cerrar_container, lbl_cerrar):
            w.bind("<Button-1>", lambda e: top.destroy())
            w.bind("<Enter>", lambda e: cerrar_container.configure(bg="#ffffff"))
            w.bind("<Leave>", lambda e: cerrar_container.configure(bg="#f8f8f2"))

    def dialogo_agregar_juego(self):
        top = tk.Toplevel(self.root)
        top.title("Añadir Nuevo Juego")
        top.resizable(False, False)
        top.configure(bg="#282a36")
        top.grab_set()
        self.forzar_ventana_al_frente(top)

        main_box = tk.Frame(top, bg="#282a36", padx=20, pady=10)
        main_box.pack(fill="both", expand=True)

        tk.Label(main_box, text="Nombre del Juego:", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_titulo = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_titulo.pack(fill="x", ipady=2)
        entry_titulo.focus()

        tk.Label(main_box, text="Plataforma:", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        combo_plat = ttk.Combobox(main_box, values=LISTA_PLATAFORMAS, font=("Helvetica", 10), state="readonly")
        combo_plat.pack(fill="x", ipady=2)
        combo_plat.set("PS5")

        tk.Label(main_box, text="Edición:", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        combo_ed = ttk.Combobox(main_box, values=LISTA_EDICIONES, font=("Helvetica", 10), state="readonly")
        combo_ed.pack(fill="x", ipady=2)
        combo_ed.set("Ed. Estándar")

        tk.Label(main_box, text="Código de juego (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_codigo = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_codigo.pack(fill="x", ipady=2)

        tk.Label(main_box, text="Código de barras (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_barras = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_barras.pack(fill="x", ipady=2)

        tk.Label(main_box, text="Tienda de Compra -- Nº Ticket (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_tienda = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_tienda.pack(fill="x", ipady=2)

        # Campo Ticket (Archivo adjunto)
        tk.Label(main_box, text="Archivo de Ticket (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        ticket_row_frame = tk.Frame(main_box, bg="#282a36")
        ticket_row_frame.pack(fill="x")

        entry_ticket = tk.Entry(ticket_row_frame, font=("Helvetica", 9), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_ticket.pack(side="left", fill="x", expand=True, ipady=2)

        def explorar_ticket():
            archivo_elegido = filedialog.askopenfilename(title="Seleccionar archivo de ticket", filetypes=[("Todos los archivos", "*.*"), ("Imágenes", "*.jpg *.jpeg *.png"), ("PDF", "*.pdf")])
            if archivo_elegido:
                entry_ticket.delete(0, tk.END)
                entry_ticket.insert(0, archivo_elegido)

        btn_examinar_ticket = tk.Button(ticket_row_frame, text="Examinar...", command=explorar_ticket, bg="#ffb86c", fg="#282a36", font=("Helvetica", 8, "bold"), relief="flat", padx=6)
        btn_examinar_ticket.pack(side="right", padx=(5, 0))

        tk.Label(main_box, text="Precio Pagado", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_precio = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_precio.pack(fill="x", ipady=2)

        tk.Label(main_box, text="Carátula (URL o Examinar archivo):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        img_row_frame = tk.Frame(main_box, bg="#282a36")
        img_row_frame.pack(fill="x")

        entry_img = tk.Entry(img_row_frame, font=("Helvetica", 9), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_img.pack(side="left", fill="x", expand=True, ipady=2)

        def explorar_archivo():
            archivo_elegido = filedialog.askopenfilename(title="Seleccionar carátula", filetypes=[("Imágenes", "*.jpg *.jpeg *.png")])
            if archivo_elegido:
                entry_img.delete(0, tk.END)
                entry_img.insert(0, archivo_elegido)

        btn_examinar = tk.Button(img_row_frame, text="Examinar...", command=explorar_archivo, bg="#8be9fd", fg="#282a36", font=("Helvetica", 8, "bold"), relief="flat", padx=6)
        btn_examinar.pack(side="right", padx=(5, 0))

        completo_var = tk.IntVar(value=1)
        chk_completo = tk.Checkbutton(main_box, text=" ¿Juego completo (con caja y manual)?", variable=completo_var,
                                      bg="#282a36", fg="#50fa7b", selectcolor="#44475a", font=("Helvetica", 9, "bold"), activebackground="#282a36", activeforeground="#50fa7b")
        chk_completo.pack(anchor="w", pady=4)

        self.configurar_comportamiento_edicion(combo_ed, combo_plat, entry_codigo, entry_barras, chk_completo, completo_var)

        def guardar(event=None):
            titulo = entry_titulo.get().strip()
            edicion = combo_ed.get().strip()
            plataforma = "" if edicion == "Solo Steelbook" else combo_plat.get().strip()
            codigo = "" if edicion == "Solo Steelbook" else entry_codigo.get().strip()
            codigo_barras = "" if edicion == "Solo Steelbook" else entry_barras.get().strip()
            tienda_ticket = entry_tienda.get().strip()
            ticket_input = entry_ticket.get().strip()
            completo = 0 if edicion in ("Solo Cartucho", "Solo Steelbook") else completo_var.get()
            img_input = entry_img.get().strip()
            
            precio_txt = entry_precio.get().strip()
            try:
                precio = int(precio_txt) if precio_txt else 0
            except ValueError:
                messagebox.showerror("Error de precio", "El precio debe ser un número entero (sin decimales).")
                return

            if not titulo or (edicion != "Solo Steelbook" and not plataforma):
                messagebox.showerror("Faltan datos", "El nombre y la plataforma son obligatorios.")
                return

            # Guardar archivo de ticket localmente
            ticket_local = ""
            if ticket_input and os.path.exists(ticket_input):
                ticket_local = guardar_ticket_desde_archivo(ticket_input)

            imagen_local = ""
            if img_input:
                if os.path.exists(img_input):
                    imagen_local = guardar_imagen_desde_archivo(img_input)
                else:
                    imagen_local = descargar_y_guardar_imagen(img_input)
            else:
                try:
                    busqueda_url = f"https://api.rawg.io/api/games?key=67554f67623945d8b8398e0e71363e77&search={titulo}"
                    resp = requests.get(busqueda_url, timeout=4)
                    if resp.status_code == 200:
                        data = resp.json()
                        if data.get("results"):
                            url_web = data["results"][0].get("background_image", "")
                            imagen_local = descargar_y_guardar_imagen(url_web)
                except:
                    pass

            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("""INSERT INTO juegos (titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                      (titulo, plataforma if plataforma else None, edicion, codigo if codigo else None, codigo_barras if codigo_barras else None, tienda_ticket, ticket_local if ticket_local else None, completo, precio, imagen_local))
            conn.commit()
            conn.close()

            top.destroy()
            self.cargar_plataformas_y_juegos()

        btn_guardar = tk.Button(main_box, text="Guardar Juego", command=guardar,
                                bg="#50fa7b", fg="#282a36", font=("Helvetica", 10, "bold"), relief="flat", pady=4, highlightbackground="#282a36")
        btn_guardar.pack(fill="x", pady=(8, 2))

        top.bind("<Return>", guardar)
        top.bind("<Escape>", lambda e: top.destroy())
        for widget in (entry_titulo, entry_codigo, entry_barras, entry_tienda, entry_ticket, entry_precio, entry_img):
            widget.bind("<Return>", guardar)

    def dialogo_editar_juego(self, juego_id):
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url FROM juegos WHERE id = ?", (juego_id,))
        row = c.fetchone()
        conn.close()

        if not row:
            return

        titulo_ant, plat_ant, ed_ant, cod_ant, barras_ant, tienda_ant, ticket_ant, comp_ant, precio_ant, img_ant = row

        top = tk.Toplevel(self.root)
        top.title("Editar Juego")
        top.resizable(False, False)
        top.configure(bg="#282a36")
        top.grab_set()
        self.forzar_ventana_al_frente(top)

        main_box = tk.Frame(top, bg="#282a36", padx=20, pady=10)
        main_box.pack(fill="both", expand=True)

        tk.Label(main_box, text="Nombre del Juego:", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_titulo = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_titulo.insert(0, titulo_ant)
        entry_titulo.pack(fill="x", ipady=2)
        entry_titulo.focus()

        tk.Label(main_box, text="Plataforma:", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        combo_plat = ttk.Combobox(main_box, values=LISTA_PLATAFORMAS, font=("Helvetica", 10), state="readonly")
        combo_plat.pack(fill="x", ipady=2)
        if plat_ant in LISTA_PLATAFORMAS:
            combo_plat.set(plat_ant)
        else:
            combo_plat.set("PS5")

        tk.Label(main_box, text="Edición:", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        combo_ed = ttk.Combobox(main_box, values=LISTA_EDICIONES, font=("Helvetica", 10), state="readonly")
        combo_ed.pack(fill="x", ipady=2)
        if ed_ant in LISTA_EDICIONES:
            combo_ed.set(ed_ant)
        else:
            combo_ed.set("Ed. Estándar")

        tk.Label(main_box, text="Código de juego (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_codigo = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_codigo.insert(0, cod_ant if cod_ant else "")
        entry_codigo.pack(fill="x", ipady=2)

        tk.Label(main_box, text="Código de barras (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_barras = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_barras.insert(0, barras_ant if barras_ant else "")
        entry_barras.pack(fill="x", ipady=2)

        tk.Label(main_box, text="Tienda de Compra -- Nº Ticket (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_tienda = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_tienda.insert(0, tienda_ant if tienda_ant else "")
        entry_tienda.pack(fill="x", ipady=2)

        # Archivo de Ticket
        tk.Label(main_box, text="Archivo de Ticket (Opcional):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        ticket_row_frame = tk.Frame(main_box, bg="#282a36")
        ticket_row_frame.pack(fill="x")

        entry_ticket = tk.Entry(ticket_row_frame, font=("Helvetica", 9), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_ticket.insert(0, ticket_ant if ticket_ant else "")
        entry_ticket.pack(side="left", fill="x", expand=True, ipady=2)

        def explorar_ticket():
            archivo_elegido = filedialog.askopenfilename(title="Seleccionar archivo de ticket", filetypes=[("Todos los archivos", "*.*"), ("Imágenes", "*.jpg *.jpeg *.png"), ("PDF", "*.pdf")])
            if archivo_elegido:
                entry_ticket.delete(0, tk.END)
                entry_ticket.insert(0, archivo_elegido)

        btn_examinar_ticket = tk.Button(ticket_row_frame, text="Examinar...", command=explorar_ticket, bg="#ffb86c", fg="#282a36", font=("Helvetica", 8, "bold"), relief="flat", padx=6)
        btn_examinar_ticket.pack(side="right", padx=(5, 0))

        tk.Label(main_box, text="Precio Pagado", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        entry_precio = tk.Entry(main_box, font=("Helvetica", 10), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_precio.insert(0, str(precio_ant) if precio_ant is not None and precio_ant != 0 else "")
        entry_precio.pack(fill="x", ipady=2)

        tk.Label(main_box, text="Carátula (URL o Examinar archivo):", bg="#282a36", fg="white", font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(4, 1))
        img_row_frame = tk.Frame(main_box, bg="#282a36")
        img_row_frame.pack(fill="x")

        entry_img = tk.Entry(img_row_frame, font=("Helvetica", 9), bg="#44475a", fg="white", insertbackground="white", relief="flat")
        entry_img.insert(0, img_ant if img_ant else "")
        entry_img.pack(side="left", fill="x", expand=True, ipady=2)

        def explorar_archivo():
            archivo_elegido = filedialog.askopenfilename(title="Seleccionar carátula", filetypes=[("Imágenes", "*.jpg *.jpeg *.png")])
            if archivo_elegido:
                entry_img.delete(0, tk.END)
                entry_img.insert(0, archivo_elegido)

        btn_examinar = tk.Button(img_row_frame, text="Examinar...", command=explorar_archivo, bg="#8be9fd", fg="#282a36", font=("Helvetica", 8, "bold"), relief="flat", padx=6)
        btn_examinar.pack(side="right", padx=(5, 0))

        completo_var = tk.IntVar(value=comp_ant)
        chk_completo = tk.Checkbutton(main_box, text=" ¿Juego completo (con caja y manual)?", variable=completo_var,
                                      bg="#282a36", fg="#50fa7b", selectcolor="#44475a", font=("Helvetica", 9, "bold"), activebackground="#282a36", activeforeground="#50fa7b")
        chk_completo.pack(anchor="w", pady=4)

        self.configurar_comportamiento_edicion(combo_ed, combo_plat, entry_codigo, entry_barras, chk_completo, completo_var)

        def guardar_cambios(event=None):
            titulo = entry_titulo.get().strip()
            edicion = combo_ed.get().strip()
            plataforma = "" if edicion == "Solo Steelbook" else combo_plat.get().strip()
            codigo = "" if edicion == "Solo Steelbook" else entry_codigo.get().strip()
            codigo_barras = "" if edicion == "Solo Steelbook" else entry_barras.get().strip()
            tienda_ticket = entry_tienda.get().strip()
            ticket_input = entry_ticket.get().strip()
            completo = 0 if edicion in ("Solo Cartucho", "Solo Steelbook") else completo_var.get()
            img_input = entry_img.get().strip()
            
            precio_txt = entry_precio.get().strip()
            try:
                precio = int(precio_txt) if precio_txt else 0
            except ValueError:
                messagebox.showerror("Error de precio", "El precio debe ser un número entero (sin decimales).")
                return

            if not titulo or (edicion != "Solo Steelbook" and not plataforma):
                messagebox.showerror("Faltan datos", "El nombre y la plataforma son obligatorios.")
                return

            # Gestionar archivo de ticket
            ticket_local = ticket_ant
            if ticket_input != ticket_ant:
                if os.path.exists(ticket_input):
                    ticket_local = guardar_ticket_desde_archivo(ticket_input)
                else:
                    ticket_local = ticket_input
                
                if ticket_local != ticket_ant:
                    eliminar_archivo_antiguo_si_procede(ticket_ant, "ticket_archivo")

            # Gestionar carátula
            imagen_local = img_ant
            if img_input != img_ant:
                if os.path.exists(img_input):
                    imagen_local = guardar_imagen_desde_archivo(img_input)
                else:
                    imagen_local = descargar_y_guardar_imagen(img_input)
                
                if imagen_local != img_ant:
                    eliminar_archivo_antiguo_si_procede(img_ant, "imagen_url")

            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("""UPDATE juegos SET titulo = ?, plataforma = ?, edicion = ?, codigo = ?, codigo_barras = ?, tienda_ticket = ?, ticket_archivo = ?, completo = ?, precio = ?, imagen_url = ?
                         WHERE id = ?""",
                      (titulo, plataforma if plataforma else None, edicion, codigo if codigo else None, codigo_barras if codigo_barras else None, tienda_ticket, ticket_local if ticket_local else None, completo, precio, imagen_local, juego_id))
            conn.commit()
            conn.close()

            top.destroy()
            self.cargar_plataformas_y_juegos()

        btn_guardar = tk.Button(main_box, text="Guardar Cambios", command=guardar_cambios,
                                bg="#50fa7b", fg="#282a36", font=("Helvetica", 10, "bold"), relief="flat", pady=4, highlightbackground="#282a36")
        btn_guardar.pack(fill="x", pady=(8, 2))

        top.bind("<Return>", guardar_cambios)
        top.bind("<Escape>", lambda e: top.destroy())
        for widget in (entry_titulo, entry_codigo, entry_barras, entry_tienda, entry_ticket, entry_precio, entry_img):
            widget.bind("<Return>", guardar_cambios)

    def cargar_plataformas_y_juegos(self):
        self.actualizar_pestanas_plataformas()
        self.actualizar_contadores_globales()
        self.cargar_juegos()

    def cargar_juegos(self, filtro=""):
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
        self.imagenes_cache.clear()

        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        
        query = "SELECT id, titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url FROM juegos WHERE 1=1"
        params = []

        if self.plataforma_activa != "TODAS":
            if self.plataforma_activa == "Steelbook":
                query += " AND edicion = 'Solo Steelbook'"
            else:
                query += " AND plataforma = ?"
                params.append(self.plataforma_activa)

        if filtro:
            if filtro.isdigit():
                query += " AND codigo_barras LIKE ?"
                params.append(f"%{filtro}%")
            else:
                query += " AND (titulo LIKE ? OR edicion LIKE ? OR codigo LIKE ? OR codigo_barras LIKE ? OR tienda_ticket LIKE ?)"
                params.extend([f"%{filtro}%", f"%{filtro}%", f"%{filtro}%", f"%{filtro}%", f"%{filtro}%"])

        query += " ORDER BY id DESC"
        c.execute(query, params)
        juegos = c.fetchall()
        conn.close()

        if not juegos:
            tk.Label(self.scrollable_frame, text="No hay juegos en esta sección. ¡Pulsa '+ Añadir Juego' arriba!",
                     font=("Helvetica", 13), bg="#1e1e2e", fg="#6272a4").pack(pady=80, padx=150)
            return

        columnas = 4
        for idx, (juego_id, titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url) in enumerate(juegos):
            fila = idx // columnas
            col = idx % columnas

            card = tk.Frame(self.scrollable_frame, bg="#282a36", width=210, height=330, padx=8, pady=8, highlightbackground="#44475a", highlightthickness=1)
            card.grid(row=fila, column=col, padx=12, pady=12, sticky="n")
            card.pack_propagate(False)

            img_label = tk.Label(card, bg="#1e1e2e", width=140, height=130)
            img_label.pack(pady=(0, 4))
            self.cargar_imagen_async(imagen_url, img_label)

            lbl_titulo = tk.Label(card, text=titulo, font=("Helvetica", 10, "bold"), bg="#282a36", fg="#f8f8f2", wraplength=190, justify="center")
            lbl_titulo.pack()

            plat_str = f"{plataforma} • " if plataforma else ""
            detalles = f"{plat_str}{edicion}"
            lbl_det = tk.Label(card, text=detalles, font=("Helvetica", 9), bg="#282a36", fg="#bd93f9")
            lbl_det.pack(pady=1)

            if edicion == "Solo Steelbook":
                estado_texto = "📦 Solo Steelbook"
                color_estado = "#ff79c6"
            elif edicion == "Solo Cartucho":
                estado_texto = "💾 Solo Cartucho"
                color_estado = "#ffb86c"
            else:
                estado_texto = "✅ Completo (CIB)" if completo else "⚠️ Incompleto"
                color_estado = "#50fa7b" if completo else "#ffb86c"

            lbl_estado = tk.Label(card, text=estado_texto, font=("Helvetica", 8, "bold"), bg="#282a36", fg=color_estado)
            lbl_estado.pack(pady=2)

            bottom_actions = tk.Frame(card, bg="#282a36")
            bottom_actions.pack(side="bottom", pady=2, fill="x")

            ver_container = tk.Frame(bottom_actions, bg="#50fa7b", cursor="hand2")
            ver_container.pack(fill="x", padx=4, pady=(0, 3))
            lbl_ver = tk.Label(ver_container, text="VER DETALLES", bg="#50fa7b", fg="#282a36",
                               font=("Helvetica", 8, "bold"), pady=3, cursor="hand2")
            lbl_ver.pack(fill="both", expand=True)
            
            for widget in (ver_container, lbl_ver):
                widget.bind("<Button-1>", lambda e, j_id=juego_id: self.dialogo_ver_juego(j_id))
                widget.bind("<Enter>", lambda e: ver_container.configure(bg="#69ff94"))
                widget.bind("<Leave>", lambda e: ver_container.configure(bg="#50fa7b"))

            edit_del_frame = tk.Frame(bottom_actions, bg="#282a36")
            edit_del_frame.pack()

            btn_edit = tk.Button(edit_del_frame, text="Editar", command=lambda j_id=juego_id: self.dialogo_editar_juego(j_id),
                                 bg="#8be9fd", fg="#282a36", font=("Helvetica", 8, "bold"), relief="flat", padx=8, pady=2, highlightbackground="#282a36")
            btn_edit.pack(side="left", padx=3)

            del_container = tk.Frame(edit_del_frame, bg="#ff5555", cursor="hand2")
            del_container.pack(side="left", padx=3)
            lbl_del = tk.Label(del_container, text="Eliminar", bg="#ff5555", fg="white",
                               font=("Helvetica", 8, "bold"), padx=8, pady=2, cursor="hand2")
            lbl_del.pack()
            lbl_del.bind("<Button-1>", lambda e, j_id=juego_id: self.eliminar_juego(j_id))
            lbl_del.bind("<Enter>", lambda e: del_container.configure(bg="#ff7979"))
            lbl_del.bind("<Leave>", lambda e: del_container.configure(bg="#ff5555"))

    def cargar_imagen_async(self, url_o_ruta, label):
        def tarea():
            try:
                img = None
                if url_o_ruta:
                    ruta_absoluta = url_o_ruta
                    if not os.path.isabs(url_o_ruta):
                        ruta_absoluta = os.path.join(BASE_DIR, url_o_ruta)
                    
                    if os.path.exists(ruta_absoluta):
                        img = Image.open(ruta_absoluta)
                    elif url_o_ruta.startswith("http"):
                        resp = requests.get(url_o_ruta, timeout=5)
                        img = Image.open(BytesIO(resp.content))
                
                if img is None:
                    raise ValueError("Sin imagen válida")
            except Exception:
                img = Image.new("RGB", (130, 130), color="#44475a")

            img.thumbnail((130, 130))
            photo = ImageTk.PhotoImage(img)
            self.imagenes_cache.append(photo)
            self.root.after(0, lambda: label.config(image=photo, width=130, height=130))

        threading.Thread(target=tarea, daemon=True).start()

    def eliminar_juego(self, juego_id):
        if messagebox.askyesno("Confirmar eliminación", "¿Seguro que quieres borrar este juego de tu colección?"):
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("SELECT imagen_url, ticket_archivo FROM juegos WHERE id = ?", (juego_id,))
            row = c.fetchone()
            if row:
                eliminar_archivo_antiguo_si_procede(row[0], "imagen_url")
                eliminar_archivo_antiguo_si_procede(row[1], "ticket_archivo")
            
            c.execute("DELETE FROM juegos WHERE id = ?", (juego_id,))
            conn.commit()
            conn.close()
            self.cargar_plataformas_y_juegos()

if __name__ == "__main__":
    init_db()
    root = tk.Tk()
    app = ColeccionJuegosApp(root)
    root.mainloop()