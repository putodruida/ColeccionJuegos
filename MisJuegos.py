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

LISTA_CAJAS = [
    "Plástico",
    "Steelbook",
    "Cartón",
    "Caja Cartuchos",
    "Caja Grande",
    "Other",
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
            imagen_url TEXT,
            discos TEXT,
            tipo_caja TEXT
        )
    """)
  conn.commit()
  conn.close()


def actualizar_estructura_db():
  for col, tipo in [
      ("codigo_barras", "TEXT"),
      ("ticket_archivo", "TEXT"),
      ("discos", "TEXT"),
      ("tipo_caja", "TEXT"),
  ]:
    try:
      conn = sqlite3.connect(DB_FILE)
      c = conn.cursor()
      c.execute(f"ALTER TABLE juegos ADD COLUMN {col} {tipo}")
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
    self._scroll_job = None

    self.crear_interfaz()
    self.cargar_plataformas_y_juegos()

  def configurar_ventana_modal(self, top):
    top.transient(self.root)
    top.grab_set()
    top.lift()
    top.attributes("-topmost", True)
    top.after(100, lambda: top.attributes("-topmost", False))
    top.focus_force()

  def _on_mouse_wheel(self, event):
    try:
      if event.widget.winfo_toplevel() != self.root:
        return
      if self.canvas.yview() == (0.0, 1.0):
        return

      if sys.platform == "darwin":
        paso = event.delta
        if abs(paso) > 20:
          paso = paso / 12
        self.canvas.yview_scroll(int(-1 * paso), "units")
      else:
        delta = event.delta
        if delta == 0 and hasattr(event, "num"):
          delta = -120 if event.num == 4 else 120
        unidades = -1 if delta > 0 else 1
        self.canvas.yview_scroll(unidades, "units")
    except Exception:
      pass

  def empezar_scroll_continuo(self, direccion):
    self.detener_scroll_continuo()

    def repetir():
      try:
        self.canvas.yview_scroll(direccion, "units")
        self._scroll_job = self.root.after(40, repetir)
      except Exception:
        pass

    repetir()

  def detener_scroll_continuo(self, event=None):
    if self._scroll_job:
      try:
        self.root.after_cancel(self._scroll_job)
      except Exception:
        pass
      self._scroll_job = None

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
    self.top_frame = tk.Frame(self.root, bg="#282a36", pady=12, padx=15)
    self.top_frame.pack(fill="x")

    btn_agregar_container = tk.Frame(self.top_frame, bg="#50fa7b")
    btn_agregar_container.pack(side="left")
    lbl_btn_agregar = tk.Label(
        btn_agregar_container,
        text="+ Añadir Juego",
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 11, "bold"),
        padx=12,
        pady=6,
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
        self.top_frame,
        text="Juegos Totales: 0",
        font=("Helvetica", 11, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
    )
    self.lbl_total_juegos.pack(side="left", expand=True, padx=10)

    search_right_frame = tk.Frame(self.top_frame, bg="#282a36")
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

    self.footer_right_frame = tk.Frame(self.footer_frame, bg="#282a36")
    self.footer_right_frame.pack(side="right")

    btn_exp_container = tk.Frame(self.footer_right_frame, bg="#8be9fd")
    btn_exp_container.pack(side="left", padx=4)
    lbl_exp = tk.Label(
        btn_exp_container,
        text="📥 Exportar Respaldo",
        bg="#8be9fd",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        padx=10,
        pady=4,
    )
    lbl_exp.pack()
    lbl_exp.bind("<Button-1>", lambda e: self.exportar_datos())
    lbl_exp.bind(
        "<Enter>", lambda e: btn_exp_container.configure(bg="#9effff")
    )
    lbl_exp.bind(
        "<Leave>", lambda e: btn_exp_container.configure(bg="#8be9fd")
    )

    btn_imp_container = tk.Frame(self.footer_right_frame, bg="#ffb86c")
    btn_imp_container.pack(side="left", padx=4)
    lbl_imp = tk.Label(
        btn_imp_container,
        text="📤 Importar Respaldo",
        bg="#ffb86c",
        fg="#282a36",
        font=("Helvetica", 9, "bold"),
        padx=10,
        pady=4,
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

    scroll_control_frame = tk.Frame(main_container, bg="#1e1e2e")
    scroll_control_frame.pack(side="right", fill="y", padx=(5, 0))

    btn_subir = tk.Button(
        scroll_control_frame,
        text="▲",
        bg="#f8f8f2",
        fg="#000000",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=4,
        pady=2,
    )
    btn_subir.pack(side="top", fill="x")
    btn_subir.bind(
        "<ButtonPress-1>", lambda e: self.empezar_scroll_continuo(-1)
    )
    btn_subir.bind("<ButtonRelease-1>", self.detener_scroll_continuo)

    btn_bajar = tk.Button(
        scroll_control_frame,
        text="▼",
        bg="#f8f8f2",
        fg="#000000",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=4,
        pady=2,
    )
    btn_bajar.pack(side="bottom", fill="x")
    btn_bajar.bind("<ButtonPress-1>", lambda e: self.empezar_scroll_continuo(1))
    btn_bajar.bind("<ButtonRelease-1>", self.detener_scroll_continuo)

    self.canvas = tk.Canvas(main_container, bg="#1e1e2e", highlightthickness=0)
    scrollbar = ttk.Scrollbar(
        scroll_control_frame, orient="vertical", command=self.canvas.yview
    )
    scrollbar.pack(side="top", fill="y", expand=True, pady=2)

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

    self.canvas.bind("<Configure>", self.on_canvas_configure)
    self.root.bind_all("<MouseWheel>", self._on_mouse_wheel)
    self.root.bind_all(
        "<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units")
    )
    self.root.bind_all(
        "<Button-5>", lambda e: self.canvas.yview_scroll(1, "units")
    )

  def actualizar_limite_ventana(self):
    self.root.update_idletasks()
    ancho_top = self.top_frame.winfo_reqwidth()
    ancho_nav = self.nav_frame.winfo_reqwidth()
    ancho_footer = self.footer_right_frame.winfo_reqwidth() + 40

    ancho_minimo = max(ancho_top, ancho_nav, ancho_footer, 680)
    alto_minimo = 450

    self.root.minsize(ancho_minimo, alto_minimo)
    if self.root.winfo_width() < ancho_minimo:
      self.root.geometry(f"{ancho_minimo}x{self.root.winfo_height()}")

  def on_canvas_configure(self, event):
    self.canvas.itemconfig(self.canvas_window, width=event.width)
    if self._resize_timer:
      self.root.after_cancel(self._resize_timer)
    self._resize_timer = self.root.after(150, lambda: self.cargar_juegos())

  def actualizar_contadores_globales(self):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    if self.plataforma_activa == "TODAS":
      c.execute("SELECT COUNT(*) FROM juegos WHERE edicion != 'Solo Steelbook'")
      total_val = c.fetchone()[0]
      self.lbl_total_juegos.config(text=f"Juegos Totales: {total_val}")
    elif self.plataforma_activa == "Steelbook":
      c.execute("SELECT COUNT(*) FROM juegos WHERE edicion = 'Solo Steelbook'")
      total_val = c.fetchone()[0]
      self.lbl_total_juegos.config(text=f"Juegos Steelbook: {total_val}")
    else:
      c.execute(
          "SELECT COUNT(*) FROM juegos WHERE plataforma = ?",
          (self.plataforma_activa,),
      )
      total_val = c.fetchone()[0]
      self.lbl_total_juegos.config(
          text=f"Juegos {self.plataforma_activa}: {total_val}"
      )

    conn.close()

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
    plats_db = [row[0] for row in c.fetchall()]

    c.execute("SELECT COUNT(*) FROM juegos WHERE edicion = 'Solo Steelbook'")
    count_steel = c.fetchone()[0]
    conn.close()

    plats_ordenadas = sorted([p for p in plats_db if p != "TODAS"])
    todas_plats = ["TODAS"] + plats_ordenadas
    if count_steel > 0:
      todas_plats.append("Steelbook")

    tk.Label(
        self.nav_frame,
        text="Consola:",
        font=("Helvetica", 10, "bold"),
        bg="#21222c",
        fg="#6272a4",
    ).pack(side="left", padx=(0, 10))

    opciones_desplegable = []
    self.mapeo_opciones = {}

    for plat in todas_plats:
      if plat == "TODAS":
        txt = "TODAS"
      elif plat == "Steelbook":
        txt = "Steelbook"
      else:
        txt = plat.upper()

      opciones_desplegable.append(txt)
      self.mapeo_opciones[txt] = plat

    self.combo_consola = ttk.Combobox(
        self.nav_frame,
        values=opciones_desplegable,
        font=("Helvetica", 9, "bold"),
        state="readonly",
        width=25,
    )
    self.combo_consola.pack(side="left", padx=4, pady=6)

    opcion_actual = "TODAS"
    for txt, plat in self.mapeo_opciones.items():
      if plat == self.plataforma_activa:
        opcion_actual = txt
        break
    self.combo_consola.set(opcion_actual)

    def al_seleccionar_consola(event=None):
      seleccion = self.combo_consola.get()
      plat_real = self.mapeo_opciones.get(seleccion, "TODAS")
      self.cambiar_plataforma(plat_real)

    self.combo_consola.bind("<<ComboboxSelected>>", al_seleccionar_consola)
    self.actualizar_limite_ventana()

  def cambiar_plataforma(self, plataforma):
    self.plataforma_activa = plataforma
    self.actualizar_contadores_globales()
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
      combo_caja,
      lbl_discos_titulo,
      entry_discos,
      combo_pila,
      al_cambiar_plataforma_fn,
      es_edicion=False,
  ):
    def al_cambiar_edicion(event=None):
      edicion_actual = combo_ed.get()
      if edicion_actual == "Solo Steelbook":
        completo_var.set(0)
        chk_completo.config(state="disabled")
        combo_plat.set("")
        combo_plat.config(state="disabled")
        entry_codigo.config(state="normal")
        entry_codigo.delete(0, tk.END)
        entry_codigo.config(state="disabled", bg="#383a59")
        entry_barras.config(state="normal")
        entry_barras.delete(0, tk.END)
        entry_barras.config(state="disabled", bg="#383a59")
        combo_caja.config(state="readonly")
        combo_caja.set("Steelbook")
        combo_caja.config(state="disabled")
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        combo_pila.set("")
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal")
        entry_discos.delete(0, tk.END)
        entry_discos.config(state="disabled", bg="#383a59")
      else:
        if str(combo_caja.cget("state")) == "disabled":
          combo_caja.config(state="readonly")
          combo_caja.set("")
        if edicion_actual == "Solo Cartucho":
          completo_var.set(0)
          chk_completo.config(state="disabled")
          combo_plat.config(state="readonly")
          entry_codigo.config(state="normal", bg="#44475a")
          entry_barras.config(state="normal", bg="#44475a")
        else:
          chk_completo.config(state="normal")
          combo_plat.config(state="readonly")
          entry_codigo.config(state="normal", bg="#44475a")
          entry_barras.config(state="normal", bg="#44475a")
        al_cambiar_plataforma_fn()

    combo_ed.bind("<<ComboboxSelected>>", al_cambiar_edicion)
    al_cambiar_edicion()

  def copiar_al_portapapeles_con_popup(self, texto, widget_referencia):
    self.root.clipboard_clear()
    self.root.clipboard_append(texto)

    popup = tk.Toplevel(self.root)
    popup.overrideredirect(True)
    popup.configure(bg="#50fa7b")

    lbl_pop = tk.Label(
        popup,
        text=" ¡Copiado! ",
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 8, "bold"),
        padx=4,
        pady=1,
    )
    lbl_pop.pack()

    try:
      x = widget_referencia.winfo_rootx()
      y = widget_referencia.winfo_rooty() + widget_referencia.winfo_height() + 2
      popup.geometry(f"+{x}+{y}")
    except Exception:
      pass

    popup.after(1200, popup.destroy)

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
    self.configurar_ventana_modal(top_sel)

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

  # --- MODAL DETALLES ---
  def dialogo_ver_juego(self, juego_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT titulo, plataforma, edicion, codigo, codigo_barras,"
        " tienda_ticket, ticket_archivo, completo, precio, imagen_url, discos,"
        " tipo_caja FROM juegos WHERE id = ?",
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
        discos,
        tipo_caja,
    ) = row

    top = tk.Toplevel(self.root)
    top.title(f"Detalles: {titulo}")
    top.resizable(False, False)
    top.configure(bg="#282a36")
    self.configurar_ventana_modal(top)
    top.bind("<Escape>", lambda e: top.destroy())

    main_box = tk.Frame(top, bg="#282a36", padx=20, pady=15)
    main_box.pack(fill="both", expand=True)

    columns_frame = tk.Frame(main_box, bg="#282a36")
    columns_frame.pack(fill="both", expand=True)

    left_col = tk.Frame(columns_frame, bg="#282a36", padx=10)
    left_col.pack(side="left", fill="y", anchor="n")

    right_col = tk.Frame(columns_frame, bg="#282a36", padx=15, pady=5)
    right_col.pack(side="left", fill="both", expand=True, anchor="n")

    # --- Columna Izquierda ---
    lbl_img = tk.Label(left_col, bg="#1e1e2e", width=190, height=230)
    lbl_img.pack(pady=(0, 8))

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
        img = Image.new("RGB", (190, 230), color="#44475a")

      img.thumbnail((350, 450), Image.Resampling.LANCZOS)
      img = ImageOps.pad(
          img,
          (190, 230),
          method=Image.Resampling.LANCZOS,
          color="#1e1e2e",
          centering=(0.5, 0.5),
      )
      photo = ImageTk.PhotoImage(img)
      self.imagenes_cache.append(photo)
      top.after(0, lambda: lbl_img.config(image=photo, width=190, height=230))

    threading.Thread(target=cargar_img_grande, daemon=True).start()

    tk.Label(
        left_col,
        text=titulo,
        font=("Helvetica", 11, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
        wraplength=210,
        justify="center",
    ).pack(pady=2)

    plat_txt = plataforma if plataforma else "N/A"
    tk.Label(
        left_col,
        text=f"PLATAFORMA: {plat_txt}",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg="#bd93f9",
    ).pack(anchor="w", pady=1)
    tk.Label(
        left_col,
        text=f"EDICIÓN: {edicion}",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg="#bd93f9",
    ).pack(anchor="w", pady=1)

    # --- Columna Derecha (DETALLES COMPLETOS) ---
    tk.Label(
        right_col,
        text="DETALLES COMPLETOS",
        font=("Helvetica", 10, "bold"),
        bg="#282a36",
        fg="#ff79c6",
    ).pack(anchor="w", pady=(2, 8))

    if discos is not None and discos != "":
      pila_plats = [
          "SNES",
          "Game Boy",
          "Game Boy Color",
          "Game Boy Advance",
          "GameBoy Advance",
      ]
      if plataforma in pila_plats:
        texto_discos = f"PILA: {discos}"
      else:
        texto_discos = f"Nº DE DISCOS: {discos}"

      tk.Label(
          right_col,
          text=texto_discos,
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#ffffff",
      ).pack(anchor="w", pady=2)

    if tipo_caja:
      tk.Label(
          right_col,
          text=f"CAJA: {tipo_caja}",
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#ffffff",
      ).pack(anchor="w", pady=2)

    if codigo:
      tk.Label(
          right_col,
          text=f"CÓDIGO DE JUEGO: {codigo}",
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#8be9fd",
      ).pack(anchor="w", pady=2)

    if codigo_barras:
      row_barras = tk.Frame(right_col, bg="#282a36")
      row_barras.pack(anchor="w", pady=2, fill="x")
      tk.Label(
          row_barras,
          text=f"CÓDIGO DE BARRAS: {codigo_barras}",
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#50fa7b",
          wraplength=200,
          justify="left",
      ).pack(side="left")

      lbl_copy_barras = tk.Label(
          row_barras,
          text="📋",
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#f8f8f2",
      )
      lbl_copy_barras.pack(side="left", padx=(6, 0))
      lbl_copy_barras.bind(
          "<Button-1>",
          lambda e, t=codigo_barras, w=lbl_copy_barras: (
              self.copiar_al_portapapeles_con_popup(t, w)
          ),
      )

    if tienda_ticket or ticket_archivo:
      row_tienda = tk.Frame(right_col, bg="#282a36")
      row_tienda.pack(anchor="w", pady=2, fill="x")
      
      texto_tienda_mostrar = f"TIENDA / TICKET: {tienda_ticket}" if tienda_ticket else "TICKET ASOCIADO:"
      tk.Label(
          row_tienda,
          text=texto_tienda_mostrar,
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#50fa7b",
          wraplength=180,
          justify="left",
      ).pack(side="left")

      if tienda_ticket:
        lbl_copy_tienda = tk.Label(
            row_tienda,
            text="📋",
            font=("Helvetica", 9, "bold"),
            bg="#282a36",
            fg="#f8f8f2",
        )
        lbl_copy_tienda.pack(side="left", padx=(6, 0))
        lbl_copy_tienda.bind(
            "<Button-1>",
            lambda e, t=tienda_ticket, w=lbl_copy_tienda: (
                self.copiar_al_portapapeles_con_popup(t, w)
            ),
        )

      if ticket_archivo:
        lbl_descarga_tienda = tk.Label(
            row_tienda,
            text="📥",
            font=("Helvetica", 9, "bold"),
            bg="#282a36",
            fg="#8be9fd",
        )
        lbl_descarga_tienda.pack(side="left", padx=(6, 0))
        lbl_descarga_tienda.bind(
            "<Button-1>",
            lambda e, ta=ticket_archivo: self.descargar_copia_ticket(ta),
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
        right_col,
        text=f"ESTADO: {estado_txt}",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg=col_st,
    ).pack(anchor="w", pady=(12, 3))

    tk.Label(
        right_col,
        text=f"PRECIO PAGADO: {precio} €",
        font=("Helvetica", 9, "bold"),
        bg="#282a36",
        fg="#f8f8f2",
    ).pack(anchor="w", pady=3)

    edit_del_frame = tk.Frame(main_box, bg="#282a36")
    edit_del_frame.pack(pady=(12, 2))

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

    del_container = tk.Frame(edit_del_frame, bg="#ff5555")
    del_container.pack(side="left", padx=5)
    lbl_del = tk.Label(
        del_container,
        text="Eliminar",
        bg="#ff5555",
        fg="white",
        font=("Helvetica", 9, "bold"),
        padx=12,
        pady=4,
    )
    lbl_del.pack()
    lbl_del.bind(
        "<Button-1>", lambda e: [top.destroy(), self.eliminar_juego(juego_id)]
    )
    lbl_del.bind("<Enter>", lambda e: del_container.configure(bg="#ff7979"))
    lbl_del.bind("<Leave>", lambda e: del_container.configure(bg="#ff5555"))

  # --- MODAL AÑADIR JUEGO ---
  def dialogo_agregar_juego(self):
    top = tk.Toplevel(self.root)
    top.title("Añadir Nuevo Juego")
    top.resizable(False, False)
    top.configure(bg="#282a36")
    self.configurar_ventana_modal(top)

    self.ruta_ticket_temp = ""

    main_box = tk.Frame(top, bg="#282a36", padx=20, pady=15)
    main_box.pack(fill="both", expand=True)

    tk.Label(
        main_box,
        text="Nombre del Juego:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(0, 2))
    entry_titulo = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_titulo.pack(fill="x", ipady=2, pady=(0, 10))
    entry_titulo.focus()

    form_cols = tk.Frame(main_box, bg="#282a36")
    form_cols.pack(fill="both", expand=True)

    left_form = tk.Frame(form_cols, bg="#282a36", padx=5)
    left_form.pack(side="left", fill="both", expand=True)

    right_form = tk.Frame(form_cols, bg="#282a36", padx=5)
    right_form.pack(side="right", fill="both", expand=True)

    tk.Label(
        left_form,
        text="Plataforma:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    combo_plat = ttk.Combobox(
        left_form, values=LISTA_PLATAFORMAS, font=("Helvetica", 10), state="readonly"
    )
    combo_plat.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        left_form,
        text="Edición:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    combo_ed = ttk.Combobox(
        left_form, values=LISTA_EDICIONES, font=("Helvetica", 10), state="readonly"
    )
    combo_ed.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        left_form,
        text="Código de juego (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    entry_codigo = tk.Entry(
        left_form,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_codigo.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        left_form,
        text="Código de barras (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    entry_barras = tk.Entry(
        left_form,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_barras.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        left_form,
        text="Precio Pagado:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    entry_precio = tk.Entry(
        left_form,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_precio.pack(fill="x", ipady=2, pady=(0, 6))

    # --- Campo Dinámico: Nº de Discos / Pila ---
    lbl_discos_titulo = tk.Label(
        right_form,
        text="Nº de Discos:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    )
    lbl_discos_titulo.pack(anchor="w", pady=(2, 1))

    discos_widget_frame = tk.Frame(right_form, bg="#282a36")
    discos_widget_frame.pack(fill="x", pady=(0, 6))

    entry_discos = tk.Entry(
        discos_widget_frame,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_discos.insert(0, "1")
    entry_discos.pack(fill="x", ipady=2)

    combo_pila = ttk.Combobox(
        discos_widget_frame,
        values=["CR2025", "CR1616", "No"],
        font=("Helvetica", 10),
        state="readonly",
    )

    def al_cambiar_plataforma(event=None):
      if combo_ed.get().strip() == "Solo Steelbook":
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal")
        entry_discos.delete(0, tk.END)
        entry_discos.config(state="disabled", bg="#383a59")
        return

      plat = combo_plat.get().strip()
      pila_plats = [
          "SNES",
          "Game Boy",
          "Game Boy Color",
          "Game Boy Advance",
          "GameBoy Advance",
      ]
      nula_plats = ["DS", "3DS", "Switch", "Switch 2"]

      if plat in pila_plats:
        lbl_discos_titulo.config(text="Pila:")
        entry_discos.pack_forget()
        combo_pila.pack(fill="x", ipady=2)
      elif plat in nula_plats:
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal")
        entry_discos.delete(0, tk.END)
        entry_discos.config(state="disabled", bg="#383a59")
      else:
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal", bg="#44475a")
        if not entry_discos.get():
          entry_discos.insert(0, "1")

    combo_plat.bind("<<ComboboxSelected>>", al_cambiar_plataforma)
    al_cambiar_plataforma()

    tk.Label(
        right_form,
        text="Caja:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    combo_caja = ttk.Combobox(
        right_form, values=LISTA_CAJAS, font=("Helvetica", 10), state="readonly"
    )
    combo_caja.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        right_form,
        text="Tienda de Compra – Nº Ticket:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    
    ticket_row_frame = tk.Frame(right_form, bg="#282a36")
    ticket_row_frame.pack(fill="x", pady=(0, 6))

    entry_tienda = tk.Entry(
        ticket_row_frame,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_tienda.pack(side="left", fill="x", expand=True, ipady=2)

    def explorar_ticket():
      archivo_elegido = filedialog.askopenfilename(
          title="Seleccionar archivo de ticket",
          filetypes=[("Todos los archivos", "*.*"), ("PDFs e Imágenes", "*.pdf *.jpg *.jpeg *.png")],
      )
      if archivo_elegido:
        self.ruta_ticket_temp = archivo_elegido

    btn_examinar_ticket = tk.Button(
        ticket_row_frame,
        text="Examinar",
        command=explorar_ticket,
        bg="white",
        fg="black",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=6,
    )
    btn_examinar_ticket.pack(side="right", padx=(4, 0))

    tk.Label(
        right_form,
        text="Carátula (URL o Archivo):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    img_row_frame = tk.Frame(right_form, bg="#282a36")
    img_row_frame.pack(fill="x", pady=(0, 6))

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
    btn_examinar.pack(side="right", padx=(4, 0))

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
        pady=4,
    )
    btn_auto.pack(fill="x", pady=(4, 8))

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
    chk_completo.pack(pady=4)

    self.configurar_comportamiento_edicion(
        combo_ed,
        combo_plat,
        entry_codigo,
        entry_barras,
        chk_completo,
        completo_var,
        combo_caja,
        lbl_discos_titulo,
        entry_discos,
        combo_pila,
        al_cambiar_plataforma,
        es_edicion=False,
    )

    def guardar(event=None):
      titulo = entry_titulo.get().strip()
      edicion = combo_ed.get().strip()
      plataforma = "" if edicion == "Solo Steelbook" else combo_plat.get().strip()
      codigo = "" if edicion == "Solo Steelbook" else entry_codigo.get().strip()
      codigo_barras = (
          "" if edicion == "Solo Steelbook" else entry_barras.get().strip()
      )

      pila_plats = [
          "SNES",
          "Game Boy",
          "Game Boy Color",
          "Game Boy Advance",
          "GameBoy Advance",
      ]
      nula_plats = ["DS", "3DS", "Switch", "Switch 2"]

      if not edicion:
        messagebox.showerror("Faltan datos", "Debes seleccionar una Edición.")
        return
      if edicion != "Solo Steelbook" and not plataforma:
        messagebox.showerror(
            "Faltan datos", "Debes seleccionar una Plataforma."
        )
        return
      tipo_caja = "Steelbook" if edicion == "Solo Steelbook" else combo_caja.get().strip()
      if not tipo_caja:
        messagebox.showerror(
            "Faltan datos", "Debes seleccionar un tipo de Caja."
        )
        return

      if edicion == "Solo Steelbook" or plataforma in nula_plats:
        discos = None
      elif plataforma in pila_plats:
        discos = combo_pila.get().strip()
        if not discos:
          messagebox.showerror(
              "Faltan datos", "Debes seleccionar el tipo de Pila."
          )
          return
      else:
        discos = entry_discos.get().strip() or "1"

      tienda_ticket = entry_tienda.get().strip()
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

      if not titulo:
        messagebox.showerror(
            "Faltan datos", "El nombre del juego es obligatorio."
        )
        return

      imagen_local = ""
      if img_input:
        if os.path.exists(img_input):
          imagen_local = guardar_imagen_desde_archivo(img_input)
        else:
          imagen_local = descargar_y_guardar_imagen(img_input)

      ticket_archivo_local = ""
      if self.ruta_ticket_temp:
        if os.path.exists(self.ruta_ticket_temp):
          ticket_archivo_local = guardar_ticket_desde_archivo(self.ruta_ticket_temp)

      conn = sqlite3.connect(DB_FILE)
      c = conn.cursor()
      c.execute(
          """INSERT INTO juegos (titulo, plataforma, edicion, codigo, codigo_barras, tienda_ticket, ticket_archivo, completo, precio, imagen_url, discos, tipo_caja) 
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
          (
              titulo,
              plataforma if plataforma else None,
              edicion,
              codigo if codigo else None,
              codigo_barras if codigo_barras else None,
              tienda_ticket,
              ticket_archivo_local if ticket_archivo_local else None,
              completo,
              precio,
              imagen_local,
              discos,
              tipo_caja,
          ),
      )
      conn.commit()
      conn.close()

      top.destroy()
      self.cargar_plataformas_y_juegos()

    btn_guardar = tk.Button(
        main_box,
        text="Guardar",
        command=guardar,
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 10, "bold"),
        relief="flat",
        pady=6,
        highlightbackground="#282a36",
    )
    btn_guardar.pack(fill="x", pady=(8, 2))

    top.bind("<Return>", guardar)
    top.bind("<Escape>", lambda e: top.destroy())

  # --- MODAL EDITAR JUEGO ---
  def dialogo_editar_juego(self, juego_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "SELECT titulo, plataforma, edicion, codigo, codigo_barras,"
        " tienda_ticket, ticket_archivo, completo, precio, imagen_url, discos,"
        " tipo_caja FROM juegos WHERE id = ?",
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
        discos_ant,
        caja_ant,
    ) = row

    top = tk.Toplevel(self.root)
    top.title("Editar Juego")
    top.resizable(False, False)
    top.configure(bg="#282a36")
    self.configurar_ventana_modal(top)

    self.ruta_ticket_temp = ticket_ant if ticket_ant else ""

    main_box = tk.Frame(top, bg="#282a36", padx=20, pady=15)
    main_box.pack(fill="both", expand=True)

    tk.Label(
        main_box,
        text="Nombre del Juego:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(0, 2))
    entry_titulo = tk.Entry(
        main_box,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_titulo.insert(0, titulo_ant)
    entry_titulo.pack(fill="x", ipady=2, pady=(0, 10))
    entry_titulo.focus()

    form_cols = tk.Frame(main_box, bg="#282a36")
    form_cols.pack(fill="both", expand=True)

    left_form = tk.Frame(form_cols, bg="#282a36", padx=5)
    left_form.pack(side="left", fill="both", expand=True)

    right_form = tk.Frame(form_cols, bg="#282a36", padx=5)
    right_form.pack(side="right", fill="both", expand=True)

    tk.Label(
        left_form,
        text="Plataforma:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    combo_plat = ttk.Combobox(
        left_form, values=LISTA_PLATAFORMAS, font=("Helvetica", 10), state="readonly"
    )
    combo_plat.pack(fill="x", ipady=2, pady=(0, 6))
    if plat_ant and plat_ant in LISTA_PLATAFORMAS:
      combo_plat.set(plat_ant)

    tk.Label(
        left_form,
        text="Edición:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    combo_ed = ttk.Combobox(
        left_form, values=LISTA_EDICIONES, font=("Helvetica", 10), state="readonly"
    )
    combo_ed.pack(fill="x", ipady=2, pady=(0, 6))
    if ed_ant and ed_ant in LISTA_EDICIONES:
      combo_ed.set(ed_ant)

    tk.Label(
        left_form,
        text="Código de juego (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    entry_codigo = tk.Entry(
        left_form,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_codigo.insert(0, cod_ant if cod_ant else "")
    entry_codigo.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        left_form,
        text="Código de barras (Opcional):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    entry_barras = tk.Entry(
        left_form,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_barras.insert(0, barras_ant if barras_ant else "")
    entry_barras.pack(fill="x", ipady=2, pady=(0, 6))

    tk.Label(
        left_form,
        text="Precio Pagado:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    entry_precio = tk.Entry(
        left_form,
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
    entry_precio.pack(fill="x", ipady=2, pady=(0, 6))

    # --- Campo Dinámico: Nº de Discos / Pila ---
    lbl_discos_titulo = tk.Label(
        right_form,
        text="Nº de Discos:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    )
    lbl_discos_titulo.pack(anchor="w", pady=(2, 1))

    discos_widget_frame = tk.Frame(right_form, bg="#282a36")
    discos_widget_frame.pack(fill="x", pady=(0, 6))

    entry_discos = tk.Entry(
        discos_widget_frame,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_discos.insert(0, discos_ant if discos_ant else "1")
    entry_discos.pack(fill="x", ipady=2)

    combo_pila = ttk.Combobox(
        discos_widget_frame,
        values=["CR2025", "CR1616", "No"],
        font=("Helvetica", 10),
        state="readonly",
    )
    if discos_ant in ["CR2025", "CR1616", "No"]:
      combo_pila.set(discos_ant)

    def al_cambiar_plataforma(event=None):
      if combo_ed.get().strip() == "Solo Steelbook":
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal")
        entry_discos.delete(0, tk.END)
        entry_discos.config(state="disabled", bg="#383a59")
        return

      plat = combo_plat.get().strip()
      pila_plats = [
          "SNES",
          "Game Boy",
          "Game Boy Color",
          "Game Boy Advance",
          "GameBoy Advance",
      ]
      nula_plats = ["DS", "3DS", "Switch", "Switch 2"]

      if plat in pila_plats:
        lbl_discos_titulo.config(text="Pila:")
        entry_discos.pack_forget()
        combo_pila.pack(fill="x", ipady=2)
      elif plat in nula_plats:
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal")
        entry_discos.delete(0, tk.END)
        entry_discos.config(state="disabled", bg="#383a59")
      else:
        lbl_discos_titulo.config(text="Nº de Discos:")
        combo_pila.pack_forget()
        entry_discos.pack(fill="x", ipady=2)
        entry_discos.config(state="normal", bg="#44475a")
        if not entry_discos.get():
          entry_discos.insert(0, "1")

    combo_plat.bind("<<ComboboxSelected>>", al_cambiar_plataforma)
    al_cambiar_plataforma()

    tk.Label(
        right_form,
        text="Caja:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    combo_caja = ttk.Combobox(
        right_form, values=LISTA_CAJAS, font=("Helvetica", 10), state="readonly"
    )
    combo_caja.pack(fill="x", ipady=2, pady=(0, 6))
    if caja_ant and caja_ant in LISTA_CAJAS:
      combo_caja.set(caja_ant)

    tk.Label(
        right_form,
        text="Tienda de Compra – Nº Ticket:",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))

    ticket_row_frame = tk.Frame(right_form, bg="#282a36")
    ticket_row_frame.pack(fill="x", pady=(0, 6))

    entry_tienda = tk.Entry(
        ticket_row_frame,
        font=("Helvetica", 10),
        bg="#44475a",
        fg="white",
        insertbackground="white",
        relief="flat",
    )
    entry_tienda.insert(0, tienda_ant if tienda_ant else "")
    entry_tienda.pack(side="left", fill="x", expand=True, ipady=2)

    def explorar_ticket():
      archivo_elegido = filedialog.askopenfilename(
          title="Seleccionar archivo de ticket",
          filetypes=[("Todos los archivos", "*.*"), ("PDFs e Imágenes", "*.pdf *.jpg *.jpeg *.png")],
      )
      if archivo_elegido:
        self.ruta_ticket_temp = archivo_elegido

    btn_examinar_ticket = tk.Button(
        ticket_row_frame,
        text="Examinar",
        command=explorar_ticket,
        bg="white",
        fg="black",
        font=("Helvetica", 8, "bold"),
        relief="flat",
        padx=6,
    )
    btn_examinar_ticket.pack(side="right", padx=(4, 0))

    tk.Label(
        right_form,
        text="Carátula (URL o Archivo):",
        bg="#282a36",
        fg="white",
        font=("Helvetica", 9, "bold"),
    ).pack(anchor="w", pady=(2, 1))
    img_row_frame = tk.Frame(right_form, bg="#282a36")
    img_row_frame.pack(fill="x", pady=(0, 6))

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
    btn_examinar.pack(side="right", padx=(4, 0))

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
        pady=4,
    )
    btn_auto.pack(fill="x", pady=(4, 8))

    completo_var = tk.IntVar(value=comp_ant if comp_ant is not None else 0)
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
    chk_completo.pack(pady=4)

    self.configurar_comportamiento_edicion(
        combo_ed,
        combo_plat,
        entry_codigo,
        entry_barras,
        chk_completo,
        completo_var,
        combo_caja,
        lbl_discos_titulo,
        entry_discos,
        combo_pila,
        al_cambiar_plataforma,
        es_edicion=True,
    )

    def guardar_cambios(event=None):
      titulo = entry_titulo.get().strip()
      edicion = combo_ed.get().strip()
      plataforma = "" if edicion == "Solo Steelbook" else combo_plat.get().strip()
      codigo = "" if edicion == "Solo Steelbook" else entry_codigo.get().strip()
      codigo_barras = (
          "" if edicion == "Solo Steelbook" else entry_barras.get().strip()
      )

      pila_plats = [
          "SNES",
          "Game Boy",
          "Game Boy Color",
          "Game Boy Advance",
          "GameBoy Advance",
      ]
      nula_plats = ["DS", "3DS", "Switch", "Switch 2"]

      if not edicion:
        messagebox.showerror("Faltan datos", "Debes seleccionar una Edición.")
        return
      if edicion != "Solo Steelbook" and not plataforma:
        messagebox.showerror(
            "Faltan datos", "Debes seleccionar una Plataforma."
        )
        return
      tipo_caja = "Steelbook" if edicion == "Solo Steelbook" else combo_caja.get().strip()
      if not tipo_caja:
        messagebox.showerror(
            "Faltan datos", "Debes seleccionar un tipo de Caja."
        )
        return

      if edicion == "Solo Steelbook" or plataforma in nula_plats:
        discos = None
      elif plataforma in pila_plats:
        discos = combo_pila.get().strip()
        if not discos:
          messagebox.showerror(
              "Faltan datos", "Debes seleccionar el tipo de Pila."
          )
          return
      else:
        discos = entry_discos.get().strip() or "1"

      tienda_ticket = entry_tienda.get().strip()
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

      if not titulo:
        messagebox.showerror(
            "Faltan datos", "El nombre del juego es obligatorio."
        )
        return

      imagen_local = img_ant
      if img_input != img_ant:
        if os.path.exists(img_input):
          imagen_local = guardar_imagen_desde_archivo(img_input)
        else:
          imagen_local = descargar_y_guardar_imagen(img_input)

        if imagen_local != img_ant:
          eliminar_archivo_antiguo_si_procede(img_ant, "imagen_url")

      ticket_local = ticket_ant
      if self.ruta_ticket_temp != ticket_ant:
        if self.ruta_ticket_temp and os.path.exists(self.ruta_ticket_temp):
          ticket_local = guardar_ticket_desde_archivo(self.ruta_ticket_temp)
        elif not self.ruta_ticket_temp:
          ticket_local = ""

        if ticket_local != ticket_ant:
          eliminar_archivo_antiguo_si_procede(ticket_ant, "ticket_archivo")

      conn = sqlite3.connect(DB_FILE)
      c = conn.cursor()
      c.execute(
          """UPDATE juegos SET titulo = ?, plataforma = ?, edicion = ?, codigo = ?, codigo_barras = ?, tienda_ticket = ?, ticket_archivo = ?, completo = ?, precio = ?, imagen_url = ?, discos = ?, tipo_caja = ?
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
              discos,
              tipo_caja,
              juego_id,
          ),
      )
      conn.commit()
      conn.close()

      top.destroy()
      self.cargar_plataformas_y_juegos()

    btn_guardar = tk.Button(
        main_box,
        text="Guardar",
        command=guardar_cambios,
        bg="#50fa7b",
        fg="#282a36",
        font=("Helvetica", 10, "bold"),
        relief="flat",
        pady=6,
        highlightbackground="#282a36",
    )
    btn_guardar.pack(fill="x", pady=(8, 2))

    top.bind("<Return>", guardar_cambios)
    top.bind("<Escape>", lambda e: top.destroy())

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
          height=365,
          padx=8,
          pady=8,
          highlightbackground="#44475a",
          highlightthickness=1,
      )
      card.grid(row=fila, column=col, padx=12, pady=12, sticky="n")
      card.pack_propagate(False)

      img_label = tk.Label(card, bg="#1e1e2e", width=170, height=205)
      img_label.pack(pady=(2, 4))
      self.cargar_imagen_async(imagen_url, img_label)

      text_container = tk.Frame(card, bg="#282a36", height=38)
      text_container.pack(fill="x", pady=1)
      text_container.pack_propagate(False)

      titulo_mostrar = titulo
      if len(titulo) > 28:
        palabras = titulo.split()
        linea1 = ""
        linea2 = ""
        for palabra in palabras:
          if len(linea1 + " " + palabra) <= 18 and not linea2:
            linea1 = (linea1 + " " + palabra).strip()
          else:
            if len(linea2 + " " + palabra) <= 15:
              linea2 = (linea2 + " " + palabra).strip()
            else:
              linea2 = linea2[:12].strip() + "..."
              break
        if linea2:
          titulo_mostrar = f"{linea1}\n{linea2}"
        else:
          titulo_mostrar = linea1

      lbl_titulo = tk.Label(
          text_container,
          text=titulo_mostrar,
          font=("Helvetica", 9, "bold"),
          bg="#282a36",
          fg="#f8f8f2",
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
      lbl_estado.pack(pady=1)

      bottom_actions = tk.Frame(card, bg="#282a36")
      bottom_actions.pack(side="bottom", fill="x", pady=(2, 0))

      ver_container = tk.Frame(bottom_actions, bg="#50fa7b")
      ver_container.pack(fill="x", padx=4)
      lbl_ver = tk.Label(
          ver_container,
          text="VER DETALLES",
          bg="#50fa7b",
          fg="#282a36",
          font=("Helvetica", 9, "bold"),
          pady=5,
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
