# 🎮 Coleccionista de Juegos (Python / Tkinter)

Aplicación de escritorio ligera y portátil desarrollada en Python utilizando `tkinter` y `sqlite3` para gestionar de forma local tu colección personal de videojuegos, ediciones especiales, códigos de barras y tickets de compra.

---

## 🚀 Características Principales

* **Organización por Plataformas:** Pestañas dinámicas ordenadas por consolas y sistemas (XBOX, PlayStation, Nintendo, PC, etc.) con contadores globales.
* **Búsqueda Avanzada:** Filtrado instantáneo por texto (título, plataforma, tienda) o por código de barras numérico.
* **Autocompletado y Descarga de Portadas:** Búsqueda automática de carátulas mediante API de Wikipedia y Steam, con un selector visual y un **filtro estricto de proporciones** para evitar imágenes deformadas o horizontales.
* **Gestión de Tickets y Respaldos:** Permite adjuntar y descargar copias de los tickets de compra (imágenes o PDF) y realizar copias de seguridad completas en formato `.zip`.
* **Modo Portátil:** Base de datos SQLite local y almacenamiento estructurado de recursos en la misma carpeta del proyecto.

---

## ⚙️ Requisitos Previos en macOS

Para ejecutar esta aplicación en un Mac desde cero, necesitas tener instalado **Python 3** y las librerías necesarias.

1. **Verificar Python:**
   Abre la aplicación **Terminal** en tu Mac y comprueba si tienes Python instalado:
   ```
   python3 --version
    ```  
   (Si no lo tienes instalado, descárgalo desde la web oficial de Python o instálalo mediante Homebrew: brew install python)
   
2. Instalar las dependencias (Pillow y Requests):
Ejecuta el siguiente comando en la Terminal para instalar las librerías de procesamiento de imágenes y peticiones web de las que depende la app:
Bash
pip3 install Pillow requests

---

📥 Instalación y Puesta en Marcha
Clona o descarga este repositorio en tu ordenador:
```
  git clone [https://github.com/tu-usuario/tu-repositorio.git](https://github.com/tu-usuario/tu-repositorio.git)
  cd tu-repositorio
```
2. Ejecuta la aplicación:
Inicia el script principal de Python desde la Terminal:
```
  python3 MisJuegos.py
```
(Nota: La primera vez que ejecutes la app, se creará automáticamente la base de datos juegos_coleccion.db y las carpetas locales para carátulas y tickets).

---

## 📦 Cómo empaquetar la app en un ejecutable (.app / .exe)

Si prefieres convertir tu script en una aplicación independiente para poder abrirla con doble clic sin necesidad de usar la terminal ni instalar Python en otros equipos, puedes usar PyInstaller.

1. Instalar PyInstaller
   Abre tu terminal y ejecuta:
```
   pip3 install pyinstaller
```

2. Generar el ejecutable (Modo Ventana / Ocultar Terminal)
   Entra en la carpeta del proyecto y ejecuta el siguiente comando:

En macOS:
```
pyinstaller --noconsole --onedir --icon=icono.icns MisJuegos.py
```

En Windows:
      
```
pyinstaller --noconsole --onedir --icon=icono.ico MisJuegos.py
```

(Explicación de los parámetros: --noconsole oculta la ventana negra de comandos, --onedir empaqueta la app en una carpeta limpia dentro de dist/, y --icon asigna el icono personalizado).
Una vez finalice el proceso, encontrarás tu aplicación personalizada dentro de la carpeta dist/ColeccionJuegos.

---

## 🛠️ Solución de problemas comunes en macOS:

Si al intentar abrir o ejecutar la app por primera vez macOS te muestra un aviso de seguridad o bloqueo:
1. Ve a Ajustes del Sistema > Privacidad y seguridad.
   O haz clic derecho (o Control + clic) sobre el archivo ejecutable/script y selecciona Abrir.

2. Si experimentas bloqueos por permisos en Terminal, puedes concederle permisos de ejecución con:
```
  chmod +x MisJuegos.py
```
