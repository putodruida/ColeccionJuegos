from io import BytesIO
import hashlib
import os
import shutil
import sqlite3
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import urllib.parse
import zipfile
from PIL import Image, ImageOps, ImageTk
import requests

# --- CONFIGURACIÓN DE RUTAS Y BASE DE DATOS PORTÁTIL ---
if getattr(sys, "frozen", False):
  BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
  BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(BASE_DIR, "juegos_coleccion.db")
CARATULAS_DIR = os.path.join(BASE_DIR, "caratulas")
TICKETS_DIR = os.path.join(BASE_DIR, "tickets")
os.makedirs(CARATULAS_DIR, exist_ok=True)
os.makedirs(TICKETS_DIR, exist_ok=True)

HEADERS_WEB = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML,"
        " like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}

LISTA_PLATAFORMAS = [
    "XBOX",
    "XBOX 360",
    "XBOX ONE",
    "XBOX SERIES",
    "PC",
    "PS1",
    "PS2",
    "PS3",
    "PS4",
    "PS5",
    "PSP",
    "SNES",
    "GAME CUBE",
    "Wii",
    "Switch",
    "Switch 2",
    "Game Boy",
    "Game Boy Color",
    "GameBoy Advance",
    "DS",
    "3DS",
    "Other",
]

LISTA_EDICIONES = [
    "Ed. Coleccionista",
    "Ed. Especial",
    "Ed. Estándar",
    "Solo Cartucho",
    "Solo Steelbook",
]


def init_db():
  conn = sqlite3.connect(DB_FILE)
  c = conn.cursor()
  c.execute("""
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
    """)
  conn.commit()
  conn.close()


def actualizar_estructura_db():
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
  if not url:
    return ""
  if not url.startswith("http"):
    return url
  try:
    resp = requests.get(url, headers=HEADERS_WEB, timeout=8)
    if resp.status_code == 200:
      img = Image.open(BytesIO(resp.content))
      img.verify()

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


def es_caratula_vertical_valida(url):
  try:
    r = requests.get(url, headers=HEADERS_WEB, timeout=4)
    if r.status_code == 200:
      im = Image.open(BytesIO(r.content))
      w, h = im.size
      if h >= w or w <= h * 1.3:
        return True
  except Exception:
    pass
  return False


def buscar_candidatas_por_nombre(nombre_juego):
  if not nombre_juego:
    return []

  candidatas_brutas = []
  for lang in ["en", "es"]:
    try:
      sufijo = "video game" if lang == "en" else "videojuego"
      query = urllib.parse.quote(f"{nombre_juego} {sufijo}")
      url_search = f"https://{lang}.wikipedia.org/w/api.php?action=query&list=search&srsearch={query}&format=json"
      resp = requests.get(url_search, headers=HEADERS_WEB, timeout=5)

      if resp.status_code == 200:
        resultados = resp.json().get("query", {}).get("search", [])
        for res in resultados[:8]:
          page_id = res["pageid"]
          url_img = f"https://{lang}.wikipedia.org/w/api.php?action=query&prop=pageimages&pageids={page_id}&pithumbsize=600&format=json"
          resp_img = requests.get(url_img, headers=HEADERS_WEB, timeout=5)
          if resp_img.status_code == 200:
            pages = resp_img.json().get("query", {}).get("pages", {})
            thumb = (
                pages.get(str(page_id), {})
                .get("thumbnail", {})
                .get("source", "")
            )
            if (
                thumb
                and not thumb.lower().endswith(".svg")
                and thumb not in candidatas_brutas
            ):
              candidatas_brutas.append(thumb)
    except Exception:
      pass

  try:
    query_steam = urllib.parse.quote(nombre_juego)
    url_steam = f"https://store.steampowered.com/api/storesearch/?term={query_steam}&l=spanish&cc=ES"
    resp_steam = requests.get(url_steam, headers=HEADERS_WEB, timeout=5)
    if resp_steam.status_code == 200:
      items = resp_steam.json().get("items", [])
      for item in items[:4]:
        app_id = item.get("id")
        if app_id:
          steam_url = f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/library_600x900.jpg"
          if steam_url not in candidatas_brutas:
            candidatas_brutas.append(steam_url)
  except Exception:
    pass

  candidatas_validas = []
  for url in candidatas_brutas:
    if es_caratula_vertical_valida(url):
      candidatas_validas.append(url)

  return candidatas_validas


def consultar_api_codigo_barras(barcode):
  if not barcode:
    return None, None
  try:
    url = f"https://api.upcitemdb.com/prod/trial/lookup?upc={barcode}"
    resp = requests.get(url, headers=HEADERS_WEB, timeout=5)
    if resp.status_code == 200:
      data = resp.json()
      if data.get("items"):
        item = data["items"][0]
        titulo = item.get("title", "")
        images = item.get("images", [])
        imagen_url = images[0] if images else ""

        if imagen_url and not es_caratula_vertical_valida(imagen_url):
          imagen_url = ""

        return titulo, imagen_url
  except Exception:
    pass
  return None, None


def eliminar_archivo_antiguo_si_procede(archivo_ruta, columna_sql):
  if not archivo_ruta:
    return

  ruta_absoluta = archivo_ruta
  if not os.path.isabs(archivo_ruta):
    ruta_absoluta = os.path.join(BASE_DIR, archivo_ruta)

  if os.path.exists(ruta_absoluta):
    try:
      conn = sqlite3.connect(DB_FILE)
      c = conn.cursor()
      c.execute(
          f"SELECT COUNT(*) FROM juegos WHERE {columna_sql} = ?",
          (archivo_ruta,),
      )
      count = c.fetchone()[0]
      conn.close()

      if count <= 1:
        os.remove(ruta_absoluta)
    except Exception:
      pass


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
    self._resize_timer = None

    self.crear_interfaz()
    self.cargar_plataformas_y_juegos()

  def forzar_ventana_al_frente(self, top):
    top.lift()
    top.attributes("-topmost", True)
    top.after(100, lambda: top.attributes("-topmost", False))
    top.focus_force()

  def _on_mouse_wheel(self, event):
    try:
      # Solo hacer scroll en la lista principal si el puntero está sobre la ventana principal
      if event.widget.winfo_toplevel() != self.root:
        return

      # Comprobar si hay contenido suficiente para hacer scroll
      if self.canvas.yview() == (0.0, 1.0):
        return

      if sys.platform == "darwin":
        # En macOS, delta puede ser pequeño (1 o -1 con trackpad) o mayor con rueda
        paso = -1 * event.delta
        if paso == 0:
          paso = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(int(paso), "units")
      else:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    except Exception:
      pass

  def exportar_datos(self):
    archivo_destino = filedialog.asksaveasfilename(
        defaultextension=".zip",
        filetypes=[("Archivo ZIP de Respaldo", "*.zip")],
        title="Guardar copia de seguridad",
    )
    if not archivo_destino:
      return

    try:
      with zipfile.ZipFile(archivo_destino, "w", zipfile.ZIP_DEFLATED) as zipf:
        if os.path.exists(DB_FILE):
          zipf.write(DB_FILE, os.path.basename(DB_FILE))

        for carpeta in [CARATULAS_DIR, TICKETS_DIR]:
          if os.path.exists(carpeta):
            for root_dir, dirs, files in os.walk(carpeta):
              for file in files:
                ruta_abs = os.path.join(root_dir, file)
                ruta_relativa = os.path.relpath(ruta_abs, BASE_DIR)
                zipf.write(ruta_abs, ruta_relativa)

      messagebox.showinfo(
          "Copia de seguridad",
          "¡Datos exportados con éxito!\nYa tienes tu archivo de respaldo listo.",
      )
    except Exception as e:
      messagebox.showerror(
          "Error", f"No se pudo exportar la copia de seguridad:\n{e}"
      )

  def importar_datos(self):
    archivo_origen = filedialog.askopenfilename(
        filetypes=[("Archivo ZIP de Respaldo", "*.zip")],
        title="Seleccionar copia de seguridad para importar",
    )
    if not archivo_origen:
      return

    if not messagebox.askyesno(
        "Confirmar importación",
        "¡Atención!\nImportar una copia de seguridad sobrescribirá los datos"
        " actuales de juegos, carátulas y tickets.\n¿Deseas continuar?",
    ):
      return

    try:
      with zipfile.ZipFile(archivo_origen, "r") as zipf:
        zipf.extractall(BASE_DIR)

      actualizar_estructura_db()
      messagebox.showinfo(
          "Importación completada",
          "¡Los datos se han importado correctamente!",
      )
      self.cargar_plataformas_y_juegos()
    except Exception as e:
      messagebox.showerror(
          "Error", f"El archivo seleccionado no es válido o está dañado:\n{e}"
      )

  def crear_interfaz(self):
    top_frame = tk.Frame(self.root, bg="#282a36", pady=12, padx=15)
    top_frame.pack(fill="x")

    btn_agregar_container = tk.Frame(top_frame, bg="#50fa7b", cursor="hand2")
    btn_agregar_container.pack(side="left")
    lbl_btn_agregar = tk.Label(
        btn_agregar_container,
        text="+ Añadir Juego",
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 11, "bold"),
        padx=12,
        pady=6,
        cursor="hand2",
    )
    lbl_btn_agregar.pack()
    lbl_btn_agregar.bind(
        "<Button-1>", lambda e: self.dialogo_agregar_juego()
    )
    lbl_btn_agregar.bind(
        "<Enter>", lambda e: btn_agregar_container.configure(bg="#69ff94")
    )
    lbl_btn_agregar.bind(
        "<Leave>", lambda e: btn_agregar_container.configure(bg="#50fa7b")
    )

    self.lbl_total_juegos = tk.Label(
        top_frame,
        text="Juegos Totales: 0",
        font=("Helvetica", 11, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
    )
    self.lbl_total_juegos.pack(side="left", expand=True)

    search_right_frame = tk.Frame(top_frame, bg="#282a36")
    search_right_frame.pack(side="right")

    tk.Label(
        search_right_frame,
        text="🔍 Buscar (texto o código de barras):",
        font=("Helvetica", 11),
        bg="#282a36",
        fg="#bd93f9",
    ).pack(side="left", padx=(10, 5))
    self.entry_buscar = tk.Entry(
        search_right_frame,
        font=("Helvetica", 11),
        width=20,
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    self.entry_buscar.pack(side="left", ipady=3)
    self.entry_buscar.bind("<KeyRelease>", self.on_buscar_keyrelease)

    self.nav_frame = tk.Frame(self.root, bg="#21222c", height=45, padx=15)
    self.nav_frame.pack(fill="x")

    self.footer_frame = tk.Frame(
        self.root, bg="#282a36", height=45, padx=15, pady=6
    )
    self.footer_frame.pack(side="bottom", fill="x")

    self.footer_left_frame = tk.Frame(self.footer_frame, bg="#282a36")
    self.footer_left_frame.pack(side="left", fill="x", expand=True)

    footer_right_frame = tk.Frame(self.footer_frame, bg="#282a36")
    footer_right_frame.pack(side="right")

    btn_exp_container = tk.Frame(footer_right_frame, bg="#8be9fd", cursor="hand2")
    btn_exp_container.pack(side="left", padx=4)
    lbl_exp = tk.Label(
        btn_exp_container,
        text="📥 Exportar Respaldo",
        bg="#8be9fd",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        padx=10,
        pady=4,
        cursor="hand2",
    )
    lbl_exp.pack()
    lbl_exp.bind("<Button-1>", lambda e: self.exportar_datos())
    lbl_exp.bind(
        "<Enter>", lambda e: btn_exp_container.configure(bg="#9effff")
    )
    lbl_exp.bind(
        "<Leave>", lambda e: btn_exp_container.configure(bg="#8be9fd")
    )

    btn_imp_container = tk.Frame(footer_right_frame, bg="#ffb86c", cursor="hand2")
    btn_imp_container.pack(side="left", padx=4)
    lbl_imp = tk.Label(
        btn_imp_container,
        text="📤 Importar Respaldo",
        bg="#ffb86c",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        padx=10,
        pady=4,
        cursor="hand2",
    )
    lbl_imp.pack()
    lbl_imp.bind("<Button-1>", lambda e: self.importar_datos())
    lbl_imp.bind(
        "<Enter>", lambda e: btn_imp_container.configure(bg="#ffcb8b")
    )
    lbl_imp.bind(
        "<Leave>", lambda e: btn_imp_container.configure(bg="#ffb86c")
    )

    main_container = tk.Frame(self.root, bg="#1e1e2e")
    main_container.pack(fill="both", expand=True, padx=15, pady=15)

    self.canvas = tk.Canvas(main_container, bg="#1e1e2e", highlightthickness=0)
    scrollbar = ttk.Scrollbar(
        main_container, orient="vertical", command=self.canvas.yview
    )
    self.scrollable_frame = tk.Frame(self.canvas, bg="#1e1e2e")

    self.scrollable_frame.bind(
        "<Configure>",
        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
    )

    self.canvas_window = self.canvas.create_window(
        (0, 0), window=self.scrollable_frame, anchor="nw"
    )
    self.canvas.configure(yscrollcommand=scrollbar.set)

    self.canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    self.canvas.bind("<Configure>", self.on_canvas_configure)

    # Vincular rueda del ratón / trackpad globalmente sobre la ventana principal
    self.root.bind_all("<MouseWheel>", self._on_mouse_wheel)
    # Soporte extra para Linux (rueda arriba/abajo)
    self.root.bind_all(
        "<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units")
    )
    self.root.bind_all(
        "<Button-5>", lambda e: self.canvas.yview_scroll(1, "units")
    )

  def on_canvas_configure(self, event):
    self.canvas.itemconfig(self.canvas_window, width=event.width)
    if self._resize_timer:
      self.root.after_cancel(self._resize_timer)
    self._resize_timer = self.root.after(150, lambda: self.cargar_juegos())

  def actualizar_contadores_globales(self):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM juegos WHERE edicion != 'Solo Steelbook'")
    total_val = c.fetchone()[0]
    self.lbl_total_juegos.config(text=f"Juegos Totales: {total_val}")

    c.execute(
        "SELECT plataforma, COUNT(*) FROM juegos WHERE plataforma IS NOT NULL"
        " AND plataforma != '' GROUP BY plataforma"
    )
    conteo_dict = {row[0]: row[1] for row in c.fetchall()}

    c.execute("SELECT COUNT(*) FROM juegos WHERE edicion = 'Solo Steelbook'")
    count_steel = c.fetchone()[0]
    if count_steel > 0:
      conteo_dict["Steelbook"] = count_steel

    conn.close()

    conteo_plats = sorted(conteo_dict.items(), key=lambda x: x[0])

    for widget in self.footer_left_frame.winfo_children():
      widget.destroy()

    tk.Label(
        self.footer_left_frame,
        text="Resumen:",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg="#6272a4",
    ).pack(side="left", padx=(0, 10))

    if not conteo_plats:
      tk.Label(
          self.footer_left_frame,
          text="Sin juegos registrados",
          font=("Helvetica", 9),
          bg="#282a36",
          fg="#6272a4",
      ).pack(side="left")
      return

    for plat, count in conteo_plats:
      badge_text = f"{plat}: {count}"
      lbl_badge = tk.Label(
          self.footer_left_frame,
          text=badge_text,
          font=("Helvetica", 8, "bold"),
          bg="#44475a",
          fg="#f8f8f2",
          padx=8,
          pady=3,
      )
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
    c.execute(
        "SELECT DISTINCT plataforma FROM juegos WHERE plataforma IS NOT NULL AND"
        " plataforma != ''"
    )
    plats = [row[0] for row in c.fetchall()]

    c.execute("SELECT COUNT(*) FROM juegos WHERE edicion = 'Solo Steelbook'")
    has_steel = c.fetchone()[0] > 0
    conn.close()

    todas_plats = ["TODAS"] + sorted([p for p in plats if p != "TODAS"])
    if has_steel:
      todas_plats.append("Steelbook")

    tk.Label(
        self.nav_frame,
        text="Consola:",
        font=("Helvetica", 10, "bold"),
        bg="#21222c",
        fg="#6272a4",
    ).pack(side="left", padx=(0, 10))

    for plat in todas_plats:
      is_active = self.plataforma_activa == plat
      bg_color = "#bd93f9" if is_active else "#44475a"
      fg_color = "#282a36" if is_active else "#f8f8f2"

      lbl_tab = tk.Label(
          self.nav_frame,
          text=plat.upper(),
          bg=bg_color,
          fg=fg_color,
          font=("Helvetica", 9, "bold"),
          padx=12,
          pady=6,
          cursor="hand2",
      )
      lbl_tab.bind(
          "<Button-1>", lambda e, p=plat: self.cambiar_plataforma(p)
      )
      lbl_tab.pack(side="left", padx=4, pady=6)

  def cambiar_plataforma(self, plataforma):
    self.plataforma_activa = plataforma
    self.actualizar_pestanas_plataformas()
    self.entry_buscar.delete(0, tk.END)
    self.cargar_juegos()

  def configurar_comportamiento_edicion(
      self,
      combo_ed,
      combo_plat,
      entry_codigo,
      entry_barras,
      chk_completo,
      completo_var,
  ):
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
    if not ticket_archivo:
      return

    ruta_abs = ticket_archivo
    if not os.path.isabs(ticket_archivo):
      ruta_abs = os.path.join(BASE_DIR, ticket_archivo)

    if not os.path.exists(ruta_abs):
      messagebox.showerror(
          "Error", "El archivo de ticket no se encuentra en el disco."
      )
      return

    ext_original = os.path.splitext(ticket_archivo)[1]
    destino = filedialog.asksaveasfilename(
        defaultextension=ext_original,
        filetypes=[
            ("Archivo de Ticket", f"*{ext_original}"),
            ("Todos los archivos", "*.*"),
        ],
        title="Guardar copia del ticket",
    )
    if destino:
      try:
        shutil.copyfile(ruta_abs, destino)
        messagebox.showinfo(
            "Descarga completa", "¡Copia del ticket guardada con éxito!"
        )
      except Exception as e:
        messagebox.showerror("Error", f"No se pudo guardar el archivo:\n{e}")

  def abrir_ventana_seleccion_caratula(
      self,
      candidatas,
      entry_img_target,
      entry_titulo_target,
      titulo_sugerido="",
  ):
    top_sel = tk.Toplevel(self.root)
    top_sel.title("Seleccionar Carátula Correcta")
    top_sel.geometry("720x560")
    top_sel.configure(bg="#282a36")
    top_sel.grab_set()
    self.forzar_ventana_al_frente(top_sel)

    tk.Label(
        top_sel,
        text="Haz clic sobre la carátula correcta para asignarla:",
        font=("Helvetica", 11, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
    ).pack(pady=12)

    canvas_sel = tk.Canvas(top_sel, bg="#1e1e2e", highlightthickness=0)
    scrollbar_sel = ttk.Scrollbar(
        top_sel, orient="vertical", command=canvas_sel.yview
    )
    frame_grid = tk.Frame(canvas_sel, bg="#1e1e2e")

    frame_grid.bind(
        "<Configure>",
        lambda e: canvas_sel.configure(scrollregion=canvas_sel.bbox("all")),
    )
    canvas_sel.create_window((0, 0), window=frame_grid, anchor="nw")
    canvas_sel.configure(yscrollcommand=scrollbar_sel.set)

    canvas_sel.pack(side="left", fill="both", expand=True, padx=15, pady=10)
    scrollbar_sel.pack(side="right", fill="y", pady=10)

    self.fotos_seleccion = []

    def seleccionar(url_elegida):
      if titulo_sugerido and not entry_titulo_target.get():
        entry_titulo_target.delete(0, tk.END)
        entry_titulo_target.insert(0, titulo_sugerido)

      entry_img_target.delete(0, tk.END)
      entry_img_target.insert(0, url_elegida)
      top_sel.destroy()
      messagebox.showinfo(
          "Éxito", "¡Carátula seleccionada y asignada correctamente!"
      )

    ancho_prev = 130
    alto_prev = 170

    for idx, url_img in enumerate(candidatas):
      fila = idx // 3
      col = idx % 3

      thumb_card = tk.Frame(
          frame_grid,
          bg="#282a36",
          padx=6,
          pady=6,
          highlightbackground="#44475a",
          highlightthickness=1,
          cursor="hand2",
      )
      thumb_card.grid(row=fila, column=col, padx=12, pady=12)

      lbl_thumb = tk.Label(
          thumb_card, bg="#1e1e2e", width=ancho_prev, height=alto_prev
      )
      lbl_thumb.pack()

      try:
        resp = requests.get(url_img, headers=HEADERS_WEB, timeout=6)
        if resp.status_code == 200:
          img = Image.open(BytesIO(resp.content)).convert("RGB")
          img.thumbnail((300, 400), Image.Resampling.LANCZOS)
          img = ImageOps.pad(
              img,
              (ancho_prev, alto_prev),
              method=Image.Resampling.LANCZOS,
              color="#1e1e2e",
              centering=(0.5, 0.5),
          )
          photo = ImageTk.PhotoImage(img)
          self.fotos_seleccion.append(photo)
          lbl_thumb.config(image=photo, width=ancho_prev, height=alto_prev)
      except:
        pass

      for widget_interactivo in (thumb_card, lbl_thumb):
        widget_interactivo.bind(
            "<Button-1>", lambda e, u_val=url_img: seleccionar(u_val)
        )
        widget_interactivo.bind(
            "<Enter>", lambda e: thumb_card.configure(bg="#50fa7b")
        )
        widget_interactivo.bind(
            "<Leave>", lambda e: thumb_card.configure(bg="#282a36")
        )

    top_sel.bind("<Escape>", lambda e: top_sel.destroy())

  def dialogo_ver_juego(self, juego_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT titulo, plataforma, edicion, codigo, codigo_barras,"
        " tienda_ticket, ticket_archivo, completo, precio, imagen_url FROM"
        " juegos WHERE id = ?",
        (juego_id,),
    )
    row = c.fetchone()
    conn.close()

    if not row:
      return

    (
        titulo,
        plataforma,
        edicion,
        codigo,
        codigo_barras,
        tienda_ticket,
        ticket_archivo,
        completo,
        precio,
        imagen_url,
    ) = row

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
            img = Image.open(ruta_abs).convert("RGB")
          elif imagen_url.startswith("http"):
            resp = requests.get(imagen_url, headers=HEADERS_WEB, timeout=5)
            img = Image.open(BytesIO(resp.content)).convert("RGB")
        if img is None:
          raise ValueError()
      except:
        img = Image.new("RGB", (200, 200), color="#44475a")

      img.thumbnail((400, 400), Image.Resampling.LANCZOS)
      img = ImageOps.pad(
          img,
          (200, 200),
          method=Image.Resampling.LANCZOS,
          color="#1e1e2e",
          centering=(0.5, 0.5),
      )
      photo = ImageTk.PhotoImage(img)
      self.imagenes_cache.append(photo)
      top.after(0, lambda: lbl_img.config(image=photo, width=200, height=200))

    threading.Thread(target=cargar_img_grande, daemon=True).start()

    tk.Label(
        main_box,
        text=titulo,
        font=("Helvetica", 12, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
        wraplength=350,
        justify="center",
    ).pack(pady=1)

    plat_txt = plataforma if plataforma else "N/A"
    tk.Label(
        main_box,
        text=f"Plataforma: {plat_txt}",
        font=("Helvetica", 9),
        bg="#282a36",
        fg="#bd93f9",
    ).pack(pady=0)
    tk.Label(
        main_box,
        text=f"Edición: {edicion}",
        font=("Helvetica", 9),
        bg="#282a36",
        fg="#bd93f9",
    ).pack(pady=0)

    if codigo:
      tk.Label(
          main_box,
          text=f"Código de juego: {codigo}",
          font=("Helvetica", 9),
          bg="#282a36",
          fg="#8be9fd",
      ).pack(pady=0)

    if codigo_barras:
      tk.Label(
          main_box,
          text=f"Código de barras: {codigo_barras}",
          font=("Helvetica", 9),
          bg="#282a36",
          fg="#8be9fd",
      ).pack(pady=0)

    if tienda_ticket:
      tk.Label(
          main_box,
          text=f"Tienda / Ticket: {tienda_ticket}",
          font=("Helvetica", 9),
          bg="#282a36",
          fg="#50fa7b",
          wraplength=350,
      ).pack(pady=0)

    if ticket_archivo:
      ticket_btn_container = tk.Frame(main_box, bg="#8be9fd", cursor="hand2")
      ticket_btn_container.pack(pady=4)
      lbl_ticket_descarga = tk.Label(
          ticket_btn_container,
          text="📥 Descargar Copia de Ticket",
          bg="#8be9fd",
          fg="#282a36",
          font=("Helvetica", 8, "bold"),
          padx=10,
          pady=4,
          cursor="hand2",
      )
      lbl_ticket_descarga.pack()
      for w in (ticket_btn_container, lbl_ticket_descarga):
        w.bind(
            "<Button-1>",
            lambda e: self.descargar_copia_ticket(ticket_archivo),
        )
        w.bind(
            "<Enter>", lambda e: ticket_btn_container.configure(bg="#9effff")
        )
        w.bind(
            "<Leave>", lambda e: ticket_btn_container.configure(bg="#8be9fd")
        )

    if edicion == "Solo Steelbook":
      estado_txt = "📦 Solo Steelbook"
      col_st = "#ff79c6"
    elif edicion == "Solo Cartucho":
      estado_txt = "💾 Solo Cartucho"
      col_st = "#ffb86c"
    else:
      estado_txt = "✅ Completo (CIB)" if completo else "⚠️ Incompleto"
      col_st = "#50fa7b" if completo else "#ffb86c"

    tk.Label(
        main_box,
        text=f"Estado: {estado_txt}",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg=col_st,
    ).pack(pady=1)
    tk.Label(
        main_box,
        text=f"Precio Pagado: {precio} €",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
    ).pack(pady=1)

    edit_del_frame = tk.Frame(main_box, bg="#282a36")
    edit_del_frame.pack(pady=(10, 5))

    btn_edit = tk.Button(
        edit_del_frame,
        text="Editar",
        command=lambda: [
            top.destroy(),
            self.dialogo_editar_juego(juego_id),
        ],
        bg="#8be9fd",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        relief="flat",
        padx=12,
        pady=4,
        highlightbackground="#282a36",
    )
    btn_edit.pack(side="left", padx=5)

    del_container = tk.Frame(edit_del_frame, bg="#ff5555", cursor="hand2")
    del_container.pack(side="left", padx=5)
    lbl_del = tk.Label(
        del_container,
        text="Eliminar",
        bg="#ff5555",
        fg="white",
        font=("Helvetica", 9, "bold"),
        padx=12,
        pady=4,
        cursor="hand2",
    )
    lbl_del.pack()
    lbl_del.bind(
        "<Button-1>", lambda e: [top.destroy(), self.eliminar_juego(juego_id)]
    )
    lbl_del.bind("<Enter>", lambda e: del_container.configure(bg="#ff7979"))
    lbl_del.bind("<Leave>", lambda e: del_container.configure(bg="#ff5555"))

  def dialogo_agregar_juego(self):
    top = tk.Toplevel(self.root)
    top.title("Añadir Nuevo Juego")
    top.resizable(False, False)
    top.configure(bg="#282a36")
    top.grab_set()
    self.forzar_ventana_al_frente(top)

    main_box = tk.Frame(top, bg="#282a36", padx=20, pady=10)
    main_box.pack(fill="both", expand=True)

    tk.Label(
        main_box,
        text="Nombre del Juego:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_titulo = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_titulo.pack(fill="x", ipady=2)
    entry_titulo.focus()

    tk.Label(
        main_box,
        text="Plataforma:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    combo_plat = ttk.Combobox(
        main_box, values=LISTA_PLATAFORMAS, font=("Helvetica", 10), state="readonly"
    )
    combo_plat.pack(fill="x", ipady=2)
    combo_plat.set("PS5")

    tk.Label(
        main_box,
        text="Edición:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    combo_ed = ttk.Combobox(
        main_box, values=LISTA_EDICIONES, font=("Helvetica", 10), state="readonly"
    )
    combo_ed.pack(fill="x", ipady=2)
    combo_ed.set("Ed. Estándar")

    tk.Label(
        main_box,
        text="Código de juego (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_codigo = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_codigo.pack(fill="x", ipady=2)

    tk.Label(
        main_box,
        text="Código de barras (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_barras = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_barras.pack(fill="x", ipady=2)

    def autocompletar_por_nombre():
      titulo_ingresado = entry_titulo.get().strip()
      codigo_b = entry_barras.get().strip()

      titulo_encontrado = titulo_ingresado
      candidatas = []

      if codigo_b:
        t_auto, img_auto = consultar_api_codigo_barras(codigo_b)
        if t_auto and not titulo_encontrado:
          titulo_encontrado = t_auto
        if img_auto:
          candidatas.append(img_auto)

      if titulo_ingresado:
        candidatas_nombre = buscar_candidatas_por_nombre(titulo_ingresado)
        for img in candidatas_nombre:
          if img not in candidatas:
            candidatas.append(img)

      if candidatas:
        self.abrir_ventana_seleccion_caratula(
            candidatas, entry_img, entry_titulo, titulo_encontrado
        )
      else:
        messagebox.showwarning(
            "No encontrado",
            "No se han encontrado carátulas válidas con ese nombre o código.",
        )

    btn_auto = tk.Button(
        main_box,
        text="🔍 Buscar Portada Automáticamente",
        command=autocompletar_por_nombre,
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        relief="flat",
        pady=3,
    )
    btn_auto.pack(fill="x", pady=(4, 4))

    tk.Label(
        main_box,
        text="Tienda de Compra -- Nº Ticket (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_tienda = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_tienda.pack(fill="x", ipady=2)

    tk.Label(
        main_box,
        text="Archivo de Ticket (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    ticket_row_frame = tk.Frame(main_box, bg="#282a36")
    ticket_row_frame.pack(fill="x")

    entry_ticket = tk.Entry(
        ticket_row_frame,
        font=("Helvetica", 9),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_ticket.pack(side="left", fill="x", expand=True, ipady=2)

    def explorar_ticket():
      archivo_elegido = filedialog.askopenfilename(
          title="Seleccionar archivo de ticket",
          filetypes=[
              ("Todos los archivos", "*.*"),
              ("Imágenes", "*.jpg *.jpeg *.png"),
              ("PDF", "*.pdf"),
          ],
      )
      if archivo_elegido:
        entry_ticket.delete(0, tk.END)
        entry_ticket.insert(0, archivo_elegido)

    btn_examinar_ticket = tk.Button(
        ticket_row_frame,
        text="Examinar...",
        command=explorar_ticket,
        bg="#ffb86c",
        fg="#282a36",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=6,
    )
    btn_examinar_ticket.pack(side="right", padx=(5, 0))

    tk.Label(
        main_box,
        text="Precio Pagado",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_precio = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_precio.pack(fill="x", ipady=2)

    tk.Label(
        main_box,
        text="Carátula (URL o Examinar archivo):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    img_row_frame = tk.Frame(main_box, bg="#282a36")
    img_row_frame.pack(fill="x")

    entry_img = tk.Entry(
        img_row_frame,
        font=("Helvetica", 9),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_img.pack(side="left", fill="x", expand=True, ipady=2)

    def explorar_archivo():
      archivo_elegido = filedialog.askopenfilename(
          title="Seleccionar carátula",
          filetypes=[("Imágenes", "*.jpg *.jpeg *.png")],
      )
      if archivo_elegido:
        entry_img.delete(0, tk.END)
        entry_img.insert(0, archivo_elegido)

    btn_examinar = tk.Button(
        img_row_frame,
        text="Examinar...",
        command=explorar_archivo,
        bg="#8be9fd",
        fg="#282a36",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=6,
    )
    btn_examinar.pack(side="right", padx=(5, 0))

    completo_var = tk.IntVar(value=1)
    chk_completo = tk.Checkbutton(
        main_box,
        text=" ¿Juego completo (con caja y manual)?",
        variable=completo_var,
        bg="#282a36",
        fg="#50fa7b",
        selectcolor="#44475a",
        font=("Helvetica", 9, "bold"),
        activebackground="#282a36",
        activeforeground="#50fa7b",
    )
    chk_completo.pack(anchor="w", pady=4)

    self.configurar_comportamiento_edicion(
        combo_ed, combo_plat, entry_codigo, entry_barras, chk_completo, completo_var
    )

    def guardar(event=None):
      titulo = entry_titulo.get().strip()
      edicion = combo_ed.get().strip()
      plataforma = "" if edicion == "Solo Steelbook" else combo_plat.get().strip()
      codigo = "" if edicion == "Solo Steelbook" else entry_codigo.get().strip()
      codigo_barras = (
          "" if edicion == "Solo Steelbook" else entry_barras.get().strip()
      )
      tienda_ticket = entry_tienda.get().strip()
      ticket_input = entry_ticket.get().strip()
      completo = (
          0
          if edicion in ("Solo Cartucho", "Solo Steelbook")
          else completo_var.get()
      )
      img_input = entry_img.get().strip()

      precio_txt = entry_precio.get().strip()
      try:
        precio = int(precio_txt) if precio_txt else 0
      except ValueError:
        messagebox.showerror(
            "Error de precio",
            "El precio debe ser un número entero (sin decimales).",
        )
        return

      if not titulo or (edicion != "Solo Steelbook" and not plataforma):
        messagebox.showerror(
            "Faltan datos", "El nombre y la plataforma son obligatorios."
        )
        return

      ticket_local = ""
      if ticket_input and os.path.exists(ticket_input):
        ticket_local = guardar_ticket_desde_archivo(ticket_input)

      imagen_local = ""
      if img_input:
        if os.path.exists(img_input):
          imagen_local = guardar_imagen_desde_archivo(img_input)
        else:
          imagen_local = descargar_y_guardar_imagen(img_input)

      conn = sqlite3.connect(DB_FILE)
      c = conn.cursor()
      c.execute(
          """INSERT INTO juegos (titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
          (
              titulo,
              plataforma if plataforma else None,
              edicion,
              codigo if codigo else None,
              codigo_barras if codigo_barras else None,
              tienda_ticket,
              ticket_local if ticket_local else None,
              completo,
              precio,
              imagen_local,
          ),
      )
      conn.commit()
      conn.close()

      top.destroy()
      self.cargar_plataformas_y_juegos()

    btn_guardar = tk.Button(
        main_box,
        text="Guardar Juego",
        command=guardar,
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 10, "bold"),
        relief="flat",
        pady=4,
        highlightbackground="#282a36",
    )
    btn_guardar.pack(fill="x", pady=(8, 2))

    top.bind("<Return>", guardar)
    top.bind("<Escape>", lambda e: top.destroy())
    for widget in (
        entry_titulo,
        entry_codigo,
        entry_barras,
        entry_tienda,
        entry_ticket,
        entry_precio,
        entry_img,
    ):
      widget.bind("<Return>", guardar)

  def dialogo_editar_juego(self, juego_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT titulo, plataforma, edicion, codigo, codigo_barras,"
        " tienda_ticket, ticket_archivo, completo, precio, imagen_url FROM"
        " juegos WHERE id = ?",
        (juego_id,),
    )
    row = c.fetchone()
    conn.close()

    if not row:
      return

    (
        titulo_ant,
        plat_ant,
        ed_ant,
        cod_ant,
        barras_ant,
        tienda_ant,
        ticket_ant,
        comp_ant,
        precio_ant,
        img_ant,
    ) = row

    top = tk.Toplevel(self.root)
    top.title("Editar Juego")
    top.resizable(False, False)
    top.configure(bg="#282a36")
    top.grab_set()
    self.forzar_ventana_al_frente(top)

    main_box = tk.Frame(top, bg="#282a36", padx=20, pady=10)
    main_box.pack(fill="both", expand=True)

    tk.Label(
        main_box,
        text="Nombre del Juego:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_titulo = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_titulo.insert(0, titulo_ant)
    entry_titulo.pack(fill="x", ipady=2)
    entry_titulo.focus()

    tk.Label(
        main_box,
        text="Plataforma:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    combo_plat = ttk.Combobox(
        main_box, values=LISTA_PLATAFORMAS, font=("Helvetica", 10), state="readonly"
    )
    combo_plat.pack(fill="x", ipady=2)
    if plat_ant in LISTA_PLATAFORMAS:
      combo_plat.set(plat_ant)
    else:
      combo_plat.set("PS5")

    tk.Label(
        main_box,
        text="Edición:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    combo_ed = ttk.Combobox(
        main_box, values=LISTA_EDICIONES, font=("Helvetica", 10), state="readonly"
    )
    combo_ed.pack(fill="x", ipady=2)
    if ed_ant in LISTA_EDICIONES:
      combo_ed.set(ed_ant)
    else:
      combo_ed.set("Ed. Estándar")

    tk.Label(
        main_box,
        text="Código de juego (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_codigo = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_codigo.insert(0, cod_ant if cod_ant else "")
    entry_codigo.pack(fill="x", ipady=2)

    tk.Label(
        main_box,
        text="Código de barras (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_barras = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_barras.insert(0, barras_ant if barras_ant else "")
    entry_barras.pack(fill="x", ipady=2)

    def autocompletar_por_nombre():
      titulo_ingresado = entry_titulo.get().strip()
      codigo_b = entry_barras.get().strip()

      titulo_encontrado = titulo_ingresado
      candidatas = []

      if codigo_b:
        t_auto, img_auto = consultar_api_codigo_barras(codigo_b)
        if t_auto and not titulo_encontrado:
          titulo_encontrado = t_auto
        if img_auto:
          candidatas.append(img_auto)

      if titulo_ingresado:
        candidatas_nombre = buscar_candidatas_por_nombre(titulo_ingresado)
        for img in candidatas_nombre:
          if img not in candidatas:
            candidatas.append(img)

      if candidatas:
        self.abrir_ventana_seleccion_caratula(
            candidatas, entry_img, entry_titulo, titulo_encontrado
        )
      else:
        messagebox.showwarning(
            "No encontrado",
            "No se han encontrado carátulas válidas con ese nombre o código.",
        )

    btn_auto = tk.Button(
        main_box,
        text="🔍 Buscar Portada Automáticamente",
        command=autocompletar_por_nombre,
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        relief="flat",
        pady=3,
    )
    btn_auto.pack(fill="x", pady=(4, 4))

    tk.Label(
        main_box,
        text="Tienda de Compra -- Nº Ticket (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_tienda = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_tienda.insert(0, tienda_ant if tienda_ant else "")
    entry_tienda.pack(fill="x", ipady=2)

    tk.Label(
        main_box,
        text="Archivo de Ticket (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    ticket_row_frame = tk.Frame(main_box, bg="#282a36")
    ticket_row_frame.pack(fill="x")

    entry_ticket = tk.Entry(
        ticket_row_frame,
        font=("Helvetica", 9),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_ticket.insert(0, ticket_ant if ticket_ant else "")
    entry_ticket.pack(side="left", fill="x", expand=True, ipady=2)

    def explorar_ticket():
      archivo_elegido = filedialog.askopenfilename(
          title="Seleccionar archivo de ticket",
          filetypes=[
              ("Todos los archivos", "*.*"),
              ("Imágenes", "*.jpg *.jpeg *.png"),
              ("PDF", "*.pdf"),
          ],
      )
      if archivo_elegido:
        entry_ticket.delete(0, tk.END)
        entry_ticket.insert(0, archivo_elegido)

    btn_examinar_ticket = tk.Button(
        ticket_row_frame,
        text="Examinar...",
        command=explorar_ticket,
        bg="#ffb86c",
        fg="#282a36",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=6,
    )
    btn_examinar_ticket.pack(side="right", padx=(5, 0))

    tk.Label(
        main_box,
        text="Precio Pagado",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    entry_precio = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_precio.insert(
        0,
        str(precio_ant)
        if precio_ant is not None and precio_ant != 0
        else "",
    )
    entry_precio.pack(fill="x", ipady=2)

    tk.Label(
        main_box,
        text="Carátula (URL o Examinar archivo):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(4, 1))
    img_row_frame = tk.Frame(main_box, bg="#282a36")
    img_row_frame.pack(fill="x")

    entry_img = tk.Entry(
        img_row_frame,
        font=("Helvetica", 9),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_img.insert(0, img_ant if img_ant else "")
    entry_img.pack(side="left", fill="x", expand=True, ipady=2)

    def explorar_archivo():
      archivo_elegido = filedialog.askopenfilename(
          title="Seleccionar carátula",
          filetypes=[("Imágenes", "*.jpg *.jpeg *.png")],
      )
      if archivo_elegido:
        entry_img.delete(0, tk.END)
        entry_img.insert(0, archivo_elegido)

    btn_examinar = tk.Button(
        img_row_frame,
        text="Examinar...",
        command=explorar_archivo,
        bg="#8be9fd",
        fg="#282a36",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=6,
    )
    btn_examinar.pack(side="right", padx=(5, 0))

    completo_var = tk.IntVar(value=comp_ant)
    chk_completo = tk.Checkbutton(
        main_box,
        text=" ¿Juego completo (con caja y manual)?",
        variable=completo_var,
        bg="#282a36",
        fg="#50fa7b",
        selectcolor="#44475a",
        font=("Helvetica", 9, "bold"),
        activebackground="#282a36",
        activeforeground="#50fa7b",
    )
    chk_completo.pack(anchor="w", pady=4)

    self.configurar_comportamiento_edicion(
        combo_ed, combo_plat, entry_codigo, entry_barras, chk_completo, completo_var
    )

    def guardar_cambios(event=None):
      titulo = entry_titulo.get().strip()
      edicion = combo_ed.get().strip()
      plataforma = "" if edicion == "Solo Steelbook" else combo_plat.get().strip()
      codigo = "" if edicion == "Solo Steelbook" else entry_codigo.get().strip()
      codigo_barras = (
          "" if edicion == "Solo Steelbook" else entry_barras.get().strip()
      )
      tienda_ticket = entry_tienda.get().strip()
      ticket_input = entry_ticket.get().strip()
      completo = (
          0
          if edicion in ("Solo Cartucho", "Solo Steelbook")
          else completo_var.get()
      )
      img_input = entry_img.get().strip()

      precio_txt = entry_precio.get().strip()
      try:
        precio = int(precio_txt) if precio_txt else 0
      except ValueError:
        messagebox.showerror(
            "Error de precio",
            "El precio debe ser un número entero (sin decimales).",
        )
        return

      if not titulo or (edicion != "Solo Steelbook" and not plataforma):
        messagebox.showerror(
            "Faltan datos", "El nombre y la plataforma son obligatorios."
        )
        return

      ticket_local = ticket_ant
      if ticket_input != ticket_ant:
        if os.path.exists(ticket_input):
          ticket_local = guardar_ticket_desde_archivo(ticket_input)
        else:
          ticket_local = ticket_input

        if ticket_local != ticket_ant:
          eliminar_archivo_antiguo_si_procede(ticket_ant, "ticket_archivo")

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
      c.execute(
          """UPDATE juegos SET titulo = ?, plataforma = ?, edicion = ?, codigo = ?, codigo_barras = ?, tienda_ticket = ?, ticket_archivo = ?, completo = ?, precio = ?, imagen_url = ?
                         WHERE id = ?""",
          (
              titulo,
              plataforma if plataforma else None,
              edicion,
              codigo if codigo else None,
              codigo_barras if codigo_barras else None,
              tienda_ticket,
              ticket_local if ticket_local else None,
              completo,
              precio,
              imagen_local,
              juego_id,
          ),
      )
      conn.commit()
      conn.close()

      top.destroy()
      self.cargar_plataformas_y_juegos()

    btn_guardar = tk.Button(
        main_box,
        text="Guardar Cambios",
        command=guardar_cambios,
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 10, "bold"),
        relief="flat",
        pady=4,
        highlightbackground="#282a36",
    )
    btn_guardar.pack(fill="x", pady=(8, 2))

    top.bind("<Return>", guardar_cambios)
    top.bind("<Escape>", lambda e: top.destroy())
    for widget in (
        entry_titulo,
        entry_codigo,
        entry_barras,
        entry_tienda,
        entry_ticket,
        entry_precio,
        entry_img,
    ):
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

    query = (
        "SELECT id, titulo, plataforma, edicion, codigo, codigo_barras,"
        " tienda_ticket, ticket_archivo, completo, precio, imagen_url FROM"
        " juegos WHERE 1=1"
    )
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
        query += (
            " AND (titulo LIKE ? OR edicion LIKE ? OR codigo LIKE ? OR"
            " codigo_barras LIKE ? OR tienda_ticket LIKE ?)"
        )
        params.extend(
            [
                f"%{filtro}%",
                f"%{filtro}%",
                f"%{filtro}%",
                f"%{filtro}%",
                f"%{filtro}%",
            ]
        )

    query += " ORDER BY id DESC"
    c.execute(query, params)
    juegos = c.fetchall()
    conn.close()

    if not juegos:
      tk.Label(
          self.scrollable_frame,
          text=(
              "No hay juegos en esta sección. ¡Pulsa '+ Añadir Juego' arriba!"
          ),
          font=("Helvetica", 13),
          bg="#1e1e2e",
          fg="#6272a4",
      ).pack(pady=80, padx=150)
      return

    self.scrollable_frame.update_idletasks()
    ancho_canvas = self.canvas.winfo_width()
    if ancho_canvas < 200:
      ancho_canvas = 1100

    ancho_tarjeta = 244
    columnas = max(1, ancho_canvas // ancho_tarjeta)

    for idx, (
        juego_id,
        titulo,
        plataforma,
        edicion,
        codigo,
        codigo_barras,
        tienda_ticket,
        ticket_archivo,
        completo,
        precio,
        imagen_url,
    ) in enumerate(juegos):
      fila = idx // columnas
      col = idx % columnas

      card = tk.Frame(
          self.scrollable_frame,
          bg="#282a36",
          width=220,
          height=410,
          padx=8,
          pady=8,
          highlightbackground="#44475a",
          highlightthickness=1,
      )
      card.grid(row=fila, column=col, padx=12, pady=12, sticky="n")
      card.pack_propagate(False)

      img_label = tk.Label(card, bg="#1e1e2e", width=170, height=205)
      img_label.pack(pady=(2, 6))
      self.cargar_imagen_async(imagen_url, img_label)

      text_container = tk.Frame(card, bg="#282a36", height=85)
      text_container.pack(fill="x", pady=2)
      text_container.pack_propagate(False)

      lbl_titulo = tk.Label(
          text_container,
          text=titulo,
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#f8f8f2",
          wraplength=200,
          justify="center",
      )
      lbl_titulo.pack(anchor="n")

      plat_str = f"{plataforma} • " if plataforma else ""
      detalles = f"{plat_str}{edicion}"
      lbl_det = tk.Label(
          card,
          text=detalles,
          font=("Helvetica", 8),
          bg="#282a36",
          fg="#bd93f9",
      )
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

      lbl_estado = tk.Label(
          card,
          text=estado_texto,
          font=("Helvetica", 8, "bold"),
          bg="#282a36",
          fg=color_estado,
      )
      lbl_estado.pack(pady=2)

      bottom_actions = tk.Frame(card, bg="#282a36")
      bottom_actions.pack(side="bottom", fill="x", pady=(0, 2))

      ver_container = tk.Frame(bottom_actions, bg="#50fa7b", cursor="hand2")
      ver_container.pack(fill="x", padx=4)
      lbl_ver = tk.Label(
          ver_container,
          text="VER DETALLES",
          bg="#50fa7b",
          fg="#282a36",
          font=("Helvetica", 9, "bold"),
          pady=6,
          cursor="hand2",
      )
      lbl_ver.pack(fill="both", expand=True)

      for widget in (ver_container, lbl_ver):
        widget.bind(
            "<Button-1>", lambda e, j_id=juego_id: self.dialogo_ver_juego(j_id)
        )
        widget.bind(
            "<Enter>", lambda e: ver_container.configure(bg="#69ff94")
        )
        widget.bind(
            "<Leave>", lambda e: ver_container.configure(bg="#50fa7b")
        )

  def cargar_imagen_async(self, url_o_ruta, label):
    def tarea():
      img = None
      try:
        if url_o_ruta:
          ruta_absoluta = url_o_ruta
          if not os.path.isabs(url_o_ruta):
            ruta_absoluta = os.path.join(BASE_DIR, url_o_ruta)

          if os.path.exists(ruta_absoluta):
            img = Image.open(ruta_absoluta).convert("RGB")
          elif url_o_ruta.startswith("http"):
            resp = requests.get(url_o_ruta, headers=HEADERS_WEB, timeout=6)
            if resp.status_code == 200:
              img = Image.open(BytesIO(resp.content)).convert("RGB")

        if img is not None:
          img.thumbnail((300, 400), Image.Resampling.LANCZOS)
          img = ImageOps.pad(
              img,
              (170, 205),
              method=Image.Resampling.LANCZOS,
              color="#1e1e2e",
              centering=(0.5, 0.5),
          )
        else:
          raise ValueError()
      except Exception:
        img = Image.new("RGB", (170, 205), color="#383a59")

      photo = ImageTk.PhotoImage(img)
      self.imagenes_cache.append(photo)
      self.root.after(
          0, lambda: label.config(image=photo, width=170, height=205)
      )

    threading.Thread(target=tarea, daemon=True).start()

  def eliminar_juego(self, juego_id):
    if messagebox.askyesno(
        "Confirmar eliminación",
        "¿Seguro que quieres borrar este juego de tu colección?",
    ):
      conn = sqlite3.connect(DB_FILE)
      c = conn.cursor()
      c.execute(
          "SELECT imagen_url, ticket_archivo FROM juegos WHERE id = ?",
          (juego_id,),
      )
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
