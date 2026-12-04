# Proyecto mini arcade por Eduardo Prado y Andrea Ceja
# Simon dice, Dinosaurio y Snake
#Se usó apoyo de IA para ciertas partes del código y corrección de errores

# ---------------------- LIBRERIAS ---------------------------------
# Pin: entradas y salidas digitales; PWM: buzzer y brillo; SPI: pantalla; ADC: pot.
from machine import Pin, PWM, SPI, ADC
from time import sleep_ms as _sleep_ms, ticks_ms, ticks_diff
from arcade_web import ArcadeWeb
import random
from st7735s import ST7735S

# El mismo secrets.py del DO11. Sin red, la arcade sigue funcionando.
try:
    from secrets import WIFI_SSID, WIFI_PASSWORD
except ImportError:
    WIFI_SSID = None
    WIFI_PASSWORD = None

# El servidor se crea al final, cuando ya conocemos los records guardados.
web = None


def sleep_ms(ms):
    """Espera cooperativa: atiende Wi-Fi sin sumar una pausa fija al juego."""
    inicio = ticks_ms()
    while True:
        if web is not None:
            web.service()
        # Restamos el tiempo que ya paso, incluyendo la atencion de la red.
        resto = ms - ticks_diff(ticks_ms(), inicio)
        if resto <= 0:
            return
        _sleep_ms(min(5, resto))


# ---------------------- CONFIGURACION ------------------------------
# El indice de cada LED coincide con el indice de su boton (amarillo, azul, rojo, blanco).
PINES_LED = [10, 11, 12, 13]
PINES_BTN = [2, 3, 6, 7]        # botones compartidos por los tres juegos y el menu
BOTON_ENTER = 0                 # indice del boton que hace de ENTER (0 = GP2)
PIN_BUZZER = 14
PIN_POT = 26                    # potenciometro (ADC0)
TONOS = [523, 659, 784, 988]    # tonos mas agudos = el buzzer suena mas fuerte
VOLUMEN_BUZZER = 50             # ciclo de trabajo del PWM en %; 50 es el maximo volumen
NIVELES_POR_ETAPA = 7
TIEMPO_RESPUESTA_MS = 5000
ARCHIVO_RECORD = 'record_simon.txt'   # guarda el total de niveles superados
DEBUG_MENU = True               # False para ocultar diagnostico en Thonny
MARGEN_POT = 1500               # evita que el menu "tiemble" entre opciones


# Viborita: botones compartidos, en orden arriba, derecha, izquierda, abajo.
# Posicion de cada direccion en PINES_BTN. El mismo numero es el
# LED que se prende (0 = amarillo, 1 = azul, 2 = rojo, 3 = blanco).
BTN_ARRIBA = 0                  # GP2 -> LED amarillo
BTN_DERECHA = 1                 # GP3 -> LED azul
BTN_IZQUIERDA = 2               # GP6 -> LED rojo
BTN_ABAJO = 3                   # GP7 -> LED blanco
COLUMNAS = 10                   # tablero de 10 x 19 celdas de 8 px
FILAS = 19                      # (la fila de arriba es el marcador)
PAREDES_MATAN = False           # False = la viborita sale por el lado contrario
CRECE_POR_MANZANA = 2           # cuadritos que crece con cada manzana
VEL_INICIAL_MS = 350            # tiempo entre movimientos al empezar
VEL_MIN_MS = 120                # tiempo minimo entre movimientos
VEL_PASO_MS = 10                # cuanto se acelera con cada manzana
ARCHIVO_RECORD_VIBORITA = 'record_viborita.txt'


# Dino
DINO_SUELO = 120                # fila (px) donde esta el suelo
DINO_X = 6                      # posicion fija del dino (px desde la izquierda)
DINO_ANCHO = 10                 # tamano del dino parado
DINO_ALTO = 12
DINO_ANCHO_AGACHADO = 13        # tamano del dino agachado
DINO_ALTO_AGACHADO = 7
DINO_SALTO = 7.5                # fuerza del salto (mas alto = brinca mas)
DINO_GRAVEDAD = 1.1             # que tan rapido cae (mas alto = salto mas corto)
DINO_CAIDA_RAPIDA = 1.5         # gravedad extra si pulsas agacharse en el aire
DINO_VEL_INICIAL = 3.0          # px que avanzan los obstaculos por cuadro
DINO_VEL_MAX = 6.0
DINO_ACELERA = 0.1              # cuanto se acelera con cada obstaculo pasado
DINO_HUECO_MIN = 22             # separacion entre obstaculos, en cuadros
DINO_HUECO_MAX = 42
DINO_PAJARO_DESDE = 3           # puntos necesarios para que salgan pajaros
DINO_PROB_PAJARO = 30           # % de obstaculos que son pajaro
DINO_CUADRO_MS = 30             # duracion de cada cuadro (unos 33 por segundo)
ARCHIVO_RECORD_DINO = 'record_dino.txt'


# Brillo FIJO de la pantalla (se ajusta una sola vez al encender).
PIN_TFT_BLK = 22                # pin conectado a BLK; None si BLK va a 3V3
BRILLO_PORCENTAJE = 50          # 0 a 100: baja este numero para menos brillo
FACTOR_COLOR = 1.0              # 1.0 = colores normales; 0.6 = colores mas tenues


# SPI0 y TFT: mismos pines que el proyecto DO11 adaptado.
PIN_TFT_SCK = 18
PIN_TFT_MOSI = 19
PIN_TFT_CS = 17
PIN_TFT_RES = 20
PIN_TFT_DC = 21


# Ajustes heredados del driver usado en el DO11.
# Si la imagen aparece corrida o los colores incorrectos,
# ajustar estas variables segun tu modulo.
TFT_X_OFFSET = 26
TFT_Y_OFFSET = 1
TFT_BGR = True
TFT_INVERT = True


def atenuar(color, factor):
    """Reduce la intensidad de un color RGB565 (factor de 0 a 1)."""
    r = int(((color >> 11) & 0x1F) * factor)
    g = int(((color >> 5) & 0x3F) * factor)
    b = int((color & 0x1F) * factor)
    return (r << 11) | (g << 5) | b


def color(c):
    """Atenua el color y voltea sus 2 bytes, que es como lo espera la
    pantalla. Asi mostrar() puede mandar la imagen sin convertirla."""
    c = atenuar(c, FACTOR_COLOR)
    return ((c & 0xFF) << 8) | (c >> 8)


# RGB565: colores elegidos para dar contraste.
NEGRO = 0x0000
BLANCO = color(0xFFFF)
AMARILLO = color(0xFFE0)
CIAN = color(0x07FF)
VERDE = color(0x07E0)
ROJO = color(0xF800)
GRIS = color(0x7BEF)
# Color de la manzana. Esta pantalla muestra los colores invertidos
# (por eso el rojo se veia azul clarito), asi que se manda el inverso
# del morado (0xA01F) para que en pantalla se vea morado.
# Si se ve verde, cambia 0x5FE0 por 0xA01F.
COLOR_MANZANA = color(0x5FE0)


# ---------------------- HARDWARE -----------------------------------
# SPI envia los datos de la imagen a la TFT. Los pines CS, DC y RES son de control.
spi = SPI(0, baudrate=20_000_000, polarity=0, phase=0,
          sck=Pin(PIN_TFT_SCK), mosi=Pin(PIN_TFT_MOSI))
tft = ST7735S(spi=spi,
              cs=Pin(PIN_TFT_CS, Pin.OUT),
              dc=Pin(PIN_TFT_DC, Pin.OUT),
              rst=Pin(PIN_TFT_RES, Pin.OUT),
              x_offset=TFT_X_OFFSET,
              y_offset=TFT_Y_OFFSET,
              bgr=TFT_BGR,
              invert=TFT_INVERT)
leds = [Pin(p, Pin.OUT) for p in PINES_LED]
# PULL_UP: sin presionar se lee 1; al conectar el boton a GND se lee 0.
botones = [Pin(p, Pin.IN, Pin.PULL_UP) for p in PINES_BTN]
# Los tres juegos comparten los mismos objetos Pin.
boton_saltar = botones[BTN_ARRIBA]     # GP2: el dino salta
boton_agachar = botones[BTN_ABAJO]     # GP7: el dino se agacha
buzzer = PWM(Pin(PIN_BUZZER))
buzzer.duty_u16(0)
# read_u16 convierte el voltaje del pot en un numero de 0 a 65535.
pot = ADC(Pin(PIN_POT))


# Luz de fondo con brillo fijo (se configura una sola vez).
if PIN_TFT_BLK is not None:
    luz_fondo = PWM(Pin(PIN_TFT_BLK))
    luz_fondo.freq(1000)
    luz_fondo.duty_u16(int(65535 * BRILLO_PORCENTAJE / 100))


# ---------------------- TFT ----------------------------------------
def mostrar():
    """Manda la imagen completa a la pantalla de un solo jalon.
    Evita la conversion de bytes pixel por pixel en Python
    y tardaba mucho (por eso el dino se veia lento)."""
    # Definimos la ventana de escritura y mandamos todo el framebuffer por SPI.
    xs, ys = tft.x_offset, tft.y_offset
    xe, ye = xs + tft.WIDTH - 1, ys + tft.HEIGHT - 1
    tft._command(0x2A, bytes((xs >> 8, xs & 255, xe >> 8, xe & 255)))
    tft._command(0x2B, bytes((ys >> 8, ys & 255, ye >> 8, ye & 255)))
    tft._command(0x2C)
    tft.cs.value(0)
    tft.dc.value(1)
    spi.write(tft.buffer)
    tft.cs.value(1)


def dividir_linea(texto, ancho=10):
    """Divide texto ASCII en renglones de hasta 10 caracteres (80/8)."""
    texto = str(texto)
    if not texto:
        return ['']
    lineas = []
    while texto:
        if len(texto) <= ancho:
            lineas.append(texto)
            break
        corte = texto.rfind(' ', 0, ancho + 1)
        if corte <= 0:
            corte = ancho
        lineas.append(texto[:corte].rstrip())
        texto = texto[corte:].lstrip()
    return lineas


def pantalla(l1='', l2='', l3='', l4=''):
    """Escribe hasta 4 mensajes, ajustados a la TFT de 80x160."""
    tft.fill(NEGRO)
    entradas = (l1, l2, l3, l4)
    renglones = []
    for numero, mensaje in enumerate(entradas):
        if mensaje:
            color = CIAN if numero == 0 else (AMARILLO if numero == 1 else BLANCO)
            for linea in dividir_linea(mensaje):
                renglones.append((linea, color))
    # Cada renglon ocupa 8 px de altura; separacion de 16 px.
    for i, (linea, color) in enumerate(renglones[:9]):
        tft.text(linea, 0, 8 + i * 16, color)
    mostrar()


# ---------------------- SONIDO Y LEDS ------------------------------
def tono(frecuencia):
    # La frecuencia determina la nota; el duty indica cuanto tiempo esta activa la senal.
    buzzer.freq(frecuencia)
    buzzer.duty_u16(int(65535 * VOLUMEN_BUZZER / 100))


def silencio():
    # Duty de 0: el buzzer deja de recibir pulsos.
    buzzer.duty_u16(0)


def apagar_leds():
    for led in leds:
        led.off()


def sonido_acierto():
    tono(1175)
    sleep_ms(150)
    silencio()


def sonido_error():
    tono(260)
    sleep_ms(400)
    tono(200)
    sleep_ms(600)
    silencio()


def animacion_victoria():
    for _ in range(4):
        for led in leds:
            led.on()
        tono(988)
        sleep_ms(200)
        apagar_leds()
        tono(1319)
        sleep_ms(200)
    silencio()


# ---------------------- RECORD ------------------------------------
# El archivo guarda UN numero: el total de niveles superados en una partida
# (etapa 1 nivel 7 = 7, etapa 2 nivel 1 = 8, etc.).
def leer_record(archivo=ARCHIVO_RECORD):
    try:
        with open(archivo) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


# Se escribe solo cuando se supera una marca. El archivo permanece al apagar la Pico.
def guardar_record(valor, archivo=ARCHIVO_RECORD):
    with open(archivo, 'w') as f:
        f.write(str(valor))


def texto_progreso(total):
    """Convierte el total de niveles a texto corto, por ejemplo 'E2 N5'."""
    if total <= 0:
        return 'E1 N0'
    etapa = (total - 1) // NIVELES_POR_ETAPA + 1
    nivel = total - (etapa - 1) * NIVELES_POR_ETAPA
    return 'E%d N%d' % (etapa, nivel)


# ---------------------- JUEGO SIMON DICE ---------------------------
def pasos_por_nivel(etapa):
    """Cuantos pasos nuevos se agregan en cada nivel: igual al numero de etapa
    (etapa 1 = 1 paso, etapa 2 = 2 pasos, etapa 3 = 3 pasos, ...)."""
    return etapa


def duracion_nivel(etapa, nivel):
    """Tiempo (ms) que dura cada luz.
    Etapa 1 empieza en 600 ms; cada etapa nueva empieza mas rapido
    y baja mas el limite, hasta un minimo de 120 ms."""
    inicio = 600 - (etapa - 1) * 100
    piso = max(120, 250 - (etapa - 1) * 40)
    return max(piso, inicio - (nivel - 1) * 20)


def mostrar_patron(patron, etapa, nivel):
    pantalla('SIMON DICE', 'Etapa %d' % etapa,
             'Niv %d/%d' % (nivel, NIVELES_POR_ETAPA), 'Observa...')
    t = duracion_nivel(etapa, nivel)
    sleep_ms(700)
    # Cada numero del patron es el indice de un LED y de su tono correspondiente.
    for i in patron:
        leds[i].on()
        tono(TONOS[i])
        sleep_ms(t)
        leds[i].off()
        silencio()
        sleep_ms(t // 3)


def leer_boton(timeout_ms):
    """Espera un boton con antirrebote; None al expirar."""
    inicio = ticks_ms()
    while ticks_diff(ticks_ms(), inicio) < timeout_ms:
        for i, b in enumerate(botones):
            if b.value() == 0:
                # Antirrebote: comprobamos que el boton siga pulsado despues de 30 ms.
                sleep_ms(30)
                if b.value() == 0:
                    leds[i].on()
                    tono(TONOS[i])
                    # Esperamos que se suelte para no contar la misma pulsacion dos veces.
                    while b.value() == 0:
                        sleep_ms(10)
                    sleep_ms(30)
                    leds[i].off()
                    silencio()
                    return i
        sleep_ms(5)
    return None


def turno_jugador(patron, etapa, nivel):
    # Comparamos cada pulsacion del jugador con el paso que toca del patron.
    for paso, esperado in enumerate(patron):
        pantalla('SIMON DICE', 'Etapa %d' % etapa,
                 'Niv %d/%d' % (nivel, NIVELES_POR_ETAPA),
                 'Paso %d/%d' % (paso + 1, len(patron)))
        if leer_boton(TIEMPO_RESPUESTA_MS) != esperado:
            return False
    return True


def anunciar_etapa(etapa_superada):
    pantalla('Pasaste la', 'etapa %d' % etapa_superada,
             'Empieza la', 'etapa %d' % (etapa_superada + 1))
    print('Pasaste la etapa %d, empieza la %d'
          % (etapa_superada, etapa_superada + 1))
    animacion_victoria()
    sleep_ms(1000)


def jugar_simon():
    record = leer_record()
    etapa = 1
    total = 0            # niveles superados en toda la partida
    perdio = False


    pantalla('SIMON DICE', 'Preparate', 'Rec ' + texto_progreso(record))
    sleep_ms(1500)


    while not perdio:                       # una vuelta = una etapa
        patron = []                         # cada etapa empieza con patron vacio
        for nivel in range(1, NIVELES_POR_ETAPA + 1):
            for _ in range(pasos_por_nivel(etapa)):
                patron.append(random.randint(0, 3))
            mostrar_patron(patron, etapa, nivel)
            if not turno_jugador(patron, etapa, nivel):
                perdio = True
                break
            total += 1
            # Actualiza los niveles superados que se muestran en vivo en la pagina.
            web.update_score(total)
            pantalla('SIMON DICE', 'Etapa %d' % etapa,
                     'Niv %d/%d' % (nivel, NIVELES_POR_ETAPA), 'Bien!')
            sonido_acierto()
            sleep_ms(600)
        if not perdio:                      # termino los niveles de la etapa
            anunciar_etapa(etapa)
            etapa += 1


    nivel_en_etapa = total - (etapa - 1) * NIVELES_POR_ETAPA
    mejor = max(record, total)
    pantalla('GAME OVER', 'Etapa %d' % etapa, 'Niv: %d' % nivel_en_etapa,
             'Rec ' + texto_progreso(mejor))
    sonido_error()


    if total > record:
        guardar_record(total)
        print('Nuevo record!')
    print('Simon dice -> etapa %d, nivel superado: %d | total: %d | record: %s'
          % (etapa, nivel_en_etapa, total, texto_progreso(mejor)))
    # Al terminar se registra una partida, su puntuacion y el promedio para la web.
    web.finish('Simon', total)
    sleep_ms(2500)


# ---------------------- JUEGO VIBORITA -----------------------------
# Direccion de cada boton: (cambio en x, cambio en y). Y crece hacia abajo.
DIRECCIONES = {
    BTN_ARRIBA: (0, -1),
    BTN_DERECHA: (1, 0),
    BTN_IZQUIERDA: (-1, 0),
    BTN_ABAJO: (0, 1),
}
# Diccionario inverso: dada una direccion sabemos que LED encender.
LED_DE_DIRECCION = {v: k for k, v in DIRECCIONES.items()}


def nueva_manzana(cuerpo):
    """Elige una celda libre al azar para la manzana."""
    while True:
        celda = (random.randint(0, COLUMNAS - 1), random.randint(0, FILAS - 1))
        if celda not in cuerpo:
            return celda


def dibujar_viborita(cuerpo, manzana, puntos):
    """Cada celda es un caracter de 8x8 px. La primera fila es el marcador."""
    tft.fill(NEGRO)
    tft.text('Pts:%d' % puntos, 0, 0, AMARILLO)
    tft.text('*', manzana[0] * 8, (manzana[1] + 1) * 8, COLOR_MANZANA)
    for i, (x, y) in enumerate(cuerpo):
        if i == 0:
            tft.text('@', x * 8, (y + 1) * 8, CIAN)      # cabeza
        else:
            tft.text('#', x * 8, (y + 1) * 8, VERDE)     # cuerpo
    mostrar()


def jugar_viborita():
    record = leer_record(ARCHIVO_RECORD_VIBORITA)
    pantalla('VIBORITA', 'Preparate', 'Rec %d' % record)
    sleep_ms(1500)


    # La viborita comienza en el centro del tablero con tres segmentos.
    cx, cy = COLUMNAS // 2, FILAS // 2
    cuerpo = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]   # la cabeza va primero
    dx, dy = 1, 0                                     # empieza hacia la derecha
    manzana = nueva_manzana(cuerpo)
    puntos = 0
    crecer = 0                                        # cuadritos que le faltan por crecer
    gano = False


    while True:
        dibujar_viborita(cuerpo, manzana, puntos)
        apagar_leds()
        leds[LED_DE_DIRECCION[(dx, dy)]].on()         # prende el LED de la direccion


        # Espera el tiempo del turno leyendo los botones de la viborita
        # (sin vuelta en U).
        espera = max(VEL_MIN_MS, VEL_INICIAL_MS - puntos * VEL_PASO_MS)
        nuevo = (dx, dy)
        inicio = ticks_ms()
        while ticks_diff(ticks_ms(), inicio) < espera:
            for idx, direccion in DIRECCIONES.items():
                if botones[idx].value() == 0 and direccion != (-dx, -dy):
                    nuevo = direccion
            sleep_ms(5)
        dx, dy = nuevo


        # Mueve la cabeza.
        nx, ny = cuerpo[0][0] + dx, cuerpo[0][1] + dy
        if PAREDES_MATAN:
            if nx < 0 or nx >= COLUMNAS or ny < 0 or ny >= FILAS:
                break
        # Con modulo, al salir por un lado aparece en el lado contrario.
        else:
            nx %= COLUMNAS
            ny %= FILAS
        come = (nx, ny) == manzana
        if come:
            crecer += CRECE_POR_MANZANA
        # Si no esta creciendo, la cola se mueve y su celda queda libre.
        if (nx, ny) in (cuerpo if crecer > 0 else cuerpo[:-1]):
            break                                 # choco con su cuerpo
        cuerpo.insert(0, (nx, ny))
        if crecer > 0:
            crecer -= 1                           # crece: la cola no se mueve
        else:
            cuerpo.pop()
        if come:
            puntos += 1
            # La web recibe los puntos acumulados cada vez que come una manzana.
            web.update_score(puntos)
            tono(1175)
            sleep_ms(50)
            silencio()
            if len(cuerpo) >= COLUMNAS * FILAS - 1:   # lleno el tablero
                gano = True
                break
            manzana = nueva_manzana(cuerpo)


    apagar_leds()
    mejor = max(record, puntos)
    if gano:
        pantalla('GANASTE!', 'Manzanas', str(puntos), 'Rec %d' % mejor)
        animacion_victoria()
    else:
        pantalla('GAME OVER', 'Manzanas', str(puntos), 'Rec %d' % mejor)
        sonido_error()
    if puntos > record:
        guardar_record(puntos, ARCHIVO_RECORD_VIBORITA)
        print('Nuevo record!')
    print('Viborita -> manzanas: %d | record: %d' % (puntos, mejor))
    # Guarda la partida una sola vez, tanto si gana como si pierde.
    web.finish('Viborita', puntos)
    sleep_ms(2500)


# ---------------------- JUEGO DINO ---------------------------------
# El dinosaurio corre solo. Los obstaculos vienen desde la derecha:
# los cactus se SALTAN (GP2) y los pajaros se esquivan AGACHANDOSE (GP7).
# Cada obstaculo es [x, ancho, bajo, alto, puntos, ya_contado, es_pajaro],
# donde "bajo" y "alto" son las alturas (px sobre el suelo) que ocupa.
CACTUS_CHICO = (4, 10, 1)       # (ancho, alto, puntos)
CACTUS_GRANDE = (6, 14, 2)
CACTUS = [CACTUS_CHICO, CACTUS_GRANDE]
PAJARO_ANCHO = 10
PAJARO_BAJO = 9                 # vuela 9 px arriba del suelo: el dino parado
PAJARO_ALTO = 16                # (12 px) choca, el agachado (7 px) pasa abajo
PAJARO_PUNTOS = 2


# El driver st7735s.py solo tiene fill, fill_rect, text y show (no tiene
# pixel ni hline), asi que todo se dibuja con fill_rect.
def rect(x, y, w, h, c):
    tft.fill_rect(x, y, w, h, c)


def dibujar_dino(x, base, paso, agachado=False):
    """Dibuja el dino con rectangulos. base = fila de sus pies."""
    if agachado:
        y0 = base - DINO_ALTO_AGACHADO
        rect(x, y0 + 1, 9, 4, VERDE)               # cuerpo estirado
        rect(x + 8, y0, 5, 3, VERDE)               # cabeza al frente
        rect(x + 11, y0 + 1, 1, 1, NEGRO)          # ojo
        largo1, largo2 = (2, 1) if paso else (1, 2)
        rect(x + 1, y0 + 5, 2, largo1, VERDE)      # patitas alternadas
        rect(x + 5, y0 + 5, 2, largo2, VERDE)
        return
    y0 = base - DINO_ALTO
    rect(x + 4, y0, 6, 4, VERDE)                   # cabeza
    rect(x + 8, y0 + 1, 1, 1, NEGRO)               # ojo
    rect(x, y0 + 4, 8, 5, VERDE)                   # cuerpo
    rect(x + 8, y0 + 5, 2, 1, VERDE)               # bracito
    largo1, largo2 = (3, 2) if paso else (2, 3)
    rect(x + 1, y0 + 9, 2, largo1, VERDE)          # patitas alternadas
    rect(x + 5, y0 + 9, 2, largo2, VERDE)


def dibujar_cactus(x, ancho, alto, suelo=DINO_SUELO):
    rect(x, suelo - alto, ancho, alto, AMARILLO)
    if alto >= 14:                                 # el cactus alto lleva brazos
        rect(x - 2, suelo - alto + 4, 2, 4, AMARILLO)
        rect(x + ancho, suelo - alto + 6, 2, 4, AMARILLO)


def dibujar_pajaro(x, y, aleteo):
    """y = fila de arriba del pajaro. Mueve las alas arriba y abajo."""
    rect(x, y + 3, 3, 2, CIAN)                     # pico y cabeza
    rect(x + 2, y + 3, 8, 3, CIAN)                 # cuerpo
    if aleteo:
        rect(x + 4, y, 3, 3, CIAN)                 # alas arriba
    else:
        rect(x + 4, y + 6, 3, 2, CIAN)             # alas abajo


def esperar_boton(boton):
    """Espera a que se pulse y se suelte un boton."""
    while boton.value() == 1:
        sleep_ms(10)
    while boton.value() == 0:
        sleep_ms(10)
    sleep_ms(150)


def instrucciones_dino(record):
    """Pantalla de inicio: controles y cuanto vale cada obstaculo."""
    tft.fill(NEGRO)
    tft.text('DINO', 0, 2, CIAN)
    tft.text('GP2 salta', 0, 14, BLANCO)
    tft.text('GP7 agacha', 0, 24, BLANCO)
    dibujar_cactus(3, CACTUS_CHICO[0], CACTUS_CHICO[1], 50)
    tft.text('Chico', 16, 38, BLANCO)
    tft.text('1 pt', 16, 47, AMARILLO)
    dibujar_cactus(3, CACTUS_GRANDE[0], CACTUS_GRANDE[1], 78)
    tft.text('Grande', 16, 64, BLANCO)
    tft.text('2 pts', 16, 73, AMARILLO)
    dibujar_pajaro(2, 93, True)
    tft.text('Pajaro', 16, 90, BLANCO)
    tft.text('2 pts', 16, 99, AMARILLO)
    tft.text('Rec %d' % record, 0, 120, GRIS)
    tft.text('Pulsa GP2', 0, 144, AMARILLO)
    mostrar()
    esperar_boton(boton_saltar)


# Los pajaros aparecen solo despues de cierto puntaje; antes hay cactus.
def nuevo_obstaculo(puntos):
    if puntos >= DINO_PAJARO_DESDE and random.randint(1, 100) <= DINO_PROB_PAJARO:
        return [80.0, PAJARO_ANCHO, PAJARO_BAJO, PAJARO_ALTO, PAJARO_PUNTOS,
                False, True]
    ancho, alto, valor = random.choice(CACTUS)
    return [80.0, ancho, 0, alto, valor, False, False]


def jugar_dino():
    record = leer_record(ARCHIVO_RECORD_DINO)
    instrucciones_dino(record)


    altura = 0.0          # pixeles del dino sobre el suelo
    vy = 0.0              # velocidad vertical (positiva = hacia arriba)
    velocidad = DINO_VEL_INICIAL
    obstaculos = []
    falta = 60.0          # pixeles que faltan para el siguiente obstaculo
    puntos = 0
    cuadro = 0
    fin_tono = 0
    suelo_desp = 0.0
    choco = False


    while not choco:
        inicio = ticks_ms()
        cuadro += 1
        # Se leen los mismos botones de Simon y Viborita (GP2 y GP7).
        saltar = boton_saltar.value() == 0
        agachar = boton_agachar.value() == 0
        en_suelo = altura <= 0 and vy <= 0


        # Salto: solo desde el suelo y si no esta agachado.
        if en_suelo and saltar and not agachar:
            vy = DINO_SALTO
            en_suelo = False
            tono(880)
            fin_tono = cuadro + 2
        if cuadro >= fin_tono:
            silencio()


        # Fisica: sube, se frena y cae. Agacharse en el aire = cae mas rapido.
        if not en_suelo:
            altura += vy
            vy -= DINO_GRAVEDAD + (DINO_CAIDA_RAPIDA if agachar else 0)
            if altura <= 0:
                altura = 0.0
                vy = 0.0
        agachado = agachar and altura <= 0
        leds[0].value(1 if altura > 0 else 0)      # LED amarillo: en el aire
        leds[3].value(1 if agachado else 0)        # LED blanco: agachado


        # Mueve los obstaculos y saca los que ya salieron de la pantalla.
        for o in obstaculos:
            o[0] -= velocidad
        if obstaculos and obstaculos[0][0] + obstaculos[0][1] < -2:
            obstaculos.pop(0)


        # Crea uno nuevo. La separacion se mide en cuadros para que siempre
        # de tiempo de caer y reaccionar, aunque el juego vaya rapido.
        falta -= velocidad
        if falta <= 0:
            obstaculos.append(nuevo_obstaculo(puntos))
            falta = velocidad * random.randint(DINO_HUECO_MIN, DINO_HUECO_MAX)


        # Tamano del dino segun si esta agachado.
        ancho = DINO_ANCHO_AGACHADO if agachado else DINO_ANCHO
        alto = DINO_ALTO_AGACHADO if agachado else DINO_ALTO
        d_bajo = altura
        d_alto = altura + alto


        # Puntos, aceleracion y choques (con 2 px de margen para ser justos).
        for o in obstaculos:
            x = int(o[0])
            if not o[5] and x + o[1] < DINO_X:     # ya lo paso: suma puntos
                o[5] = True
                puntos += o[4]
                # Actualiza la puntuacion en vivo al superar un obstaculo.
                web.update_score(puntos)
                velocidad = min(DINO_VEL_MAX, velocidad + DINO_ACELERA)
                tono(1175)
                fin_tono = cuadro + 2
            if (x < DINO_X + ancho - 2 and x + o[1] > DINO_X + 2
                    and d_bajo < o[3] - 1 and d_alto > o[2] + 1):
                choco = True


        # Dibuja todo el cuadro.
        tft.fill(NEGRO)
        tft.text('Pts:%d' % puntos, 0, 0, AMARILLO)
        rect(0, DINO_SUELO, 80, 1, BLANCO)
        suelo_desp = (suelo_desp + velocidad) % 20
        for i in range(4):                         # piedritas que se mueven
            px = int(i * 20 + 20 - suelo_desp) % 80
            rect(px, DINO_SUELO + 4 + (i % 2) * 3, 1, 1, GRIS)
        for o in obstaculos:
            if o[6]:
                dibujar_pajaro(int(o[0]), DINO_SUELO - o[3], (cuadro // 5) % 2)
            else:
                dibujar_cactus(int(o[0]), o[1], o[3])
        dibujar_dino(DINO_X, DINO_SUELO - int(altura),
                     altura <= 0 and (cuadro // 3) % 2, agachado)
        tft.text('Rec %d' % max(record, puntos), 0, 144, GRIS)
        mostrar()


        # Mantiene la misma velocidad de cuadros.
        resto = DINO_CUADRO_MS - ticks_diff(ticks_ms(), inicio)
        sleep_ms(max(0, resto))


    apagar_leds()
    silencio()
    mejor = max(record, puntos)
    pantalla('GAME OVER', 'Puntos', str(puntos), 'Rec %d' % mejor)
    sonido_error()
    if puntos > record:
        guardar_record(puntos, ARCHIVO_RECORD_DINO)
        print('Nuevo record!')
    print('Dino -> puntos: %d | record: %d' % (puntos, mejor))
    # Registra el resultado final y actualiza las estadisticas persistentes.
    web.finish('Dino', puntos)
    sleep_ms(2500)


# ---------------------- MENU (POTENCIOMETRO + BOTON) ---------------
# Cada opcion tiene el nombre del juego y la funcion que lo ejecuta.
# Solo hay 3 opciones; los records se consultan desde el navegador.
JUEGOS = [
    ('Simon', jugar_simon),
    ('Viborita', jugar_viborita),
    ('Dino', jugar_dino),
]


def leer_potenciometro():
    """Mediana de 15 muestras separadas para rechazar picos de ruido."""
    lecturas = []
    for _ in range(15):
        lecturas.append(pot.read_u16())
        sleep_ms(5)
    lecturas.sort()
    return lecturas[7]


def seleccion(valor, actual):
    """Convierte la lectura del potenciometro en una opcion del menu.
    Usa un margen para que no cambie de opcion por ruido en el borde."""
    # Divide el rango del ADC en 3 zonas (una por juego).
    n = len(JUEGOS)
    zona = 65536 // n
    nueva = min(valor // zona, n - 1)
    if actual is None:
        return nueva
    # Histeresis: conserva la seleccion si el valor esta cerca del limite.
    if actual * zona - MARGEN_POT <= valor < (actual + 1) * zona + MARGEN_POT:
        return actual
    return nueva


def reiniciar_enter():
    """Evita repetir ENTER si el boton sigue pulsado al entrar al menu."""
    global enter_crudo, enter_cambio, enter_armado
    enter_crudo = botones[BOTON_ENTER].value()
    enter_cambio = ticks_ms()
    # Solo se arma ENTER si esta suelto; evita iniciar otra partida por accidente.
    enter_armado = enter_crudo == 1


def enter_presionado():
    """Confirma al detectar una pulsacion estable, sin esperar a soltar."""
    global enter_crudo, enter_cambio, enter_armado
    ahora = ticks_ms()
    valor = botones[BOTON_ENTER].value()
    if valor != enter_crudo:
        enter_crudo = valor
        enter_cambio = ahora
        if DEBUG_MENU:
            print('GP2 cambio:', valor)
    # El estado debe durar 15 ms para considerarse una pulsacion real.
    if ticks_diff(ahora, enter_cambio) < 15:
        return False
    if valor == 1:
        enter_armado = True
        return False
    if not enter_armado:
        return False
    enter_armado = False
    if DEBUG_MENU:
        print('ENTER confirmado')
    tono(1175)
    sleep_ms(60)
    silencio()
    return True


def dibujar_menu(sel):
    tft.fill(NEGRO)
    tft.text('ARCADE', 0, 8, CIAN)
    for i, (nombre, funcion) in enumerate(JUEGOS):
        # La opcion seleccionada se distingue por el color y la flecha.
        if i == sel:
            color = VERDE
            marca = '>'
        else:
            color = BLANCO
            marca = ' '
        tft.text(marca + nombre, 0, 32 + i * 16, color)
    tft.text('Pot: elige', 0, 100, GRIS)
    tft.text('B%d: entrar' % (BOTON_ENTER + 1), 0, 114, AMARILLO)
    # Se divide la IP en dos renglones porque la TFT solo tiene 80 px de ancho.
    if web.ip:
        partes = web.ip.split('.')
        tft.text('.'.join(partes[:2]) + '.', 0, 136, CIAN)
        tft.text('.'.join(partes[2:]), 0, 148, CIAN)
    else:
        tft.text('Sin WiFi', 0, 140, GRIS)
    mostrar()


def elegir_juego():
    """Seleccion por mediana; ENTER se revisa cada 5 ms sin bloquear."""
    reiniciar_enter()
    actual = seleccion(leer_potenciometro(), None)
    dibujar_menu(actual)
    ultima_ip = web.ip
    muestras = []
    ultima_impresion = ticks_ms()
    while True:
        # Tomamos una muestra por vuelta para poder revisar ENTER entre lecturas.
        muestras.append(pot.read_u16())
        if len(muestras) == 15:
            muestras.sort()
            # La muestra central es la mediana; descarta picos aislados del ADC.
            valor = muestras[7]
            muestras = []
            nueva = seleccion(valor, actual)
            if nueva != actual:
                actual = nueva
                dibujar_menu(actual)
            ahora = ticks_ms()
            if DEBUG_MENU and ticks_diff(ahora, ultima_impresion) >= 500:
                print('ADC:', valor, '| Juego:', JUEGOS[actual][0],
                      '| GP2:', botones[BOTON_ENTER].value())
                ultima_impresion = ahora
        # Si el Wi-Fi se conecta o cambia su IP, se vuelve a dibujar el menu.
        if web.ip != ultima_ip:
            ultima_ip = web.ip
            dibujar_menu(actual)
        if enter_presionado():
            return actual
        sleep_ms(5)


def prueba_inicial():
    for i, led in enumerate(leds):
        led.on()
        tono(TONOS[i])
        sleep_ms(150)
        led.off()
    silencio()


def menu():
    # La animacion inicial permite verificar los cuatro LEDs y el buzzer.
    prueba_inicial()
    while True:
        web.set_screen('Menu')
        indice = elegir_juego()
        nombre, funcion = JUEGOS[indice]
        # Avisamos a la pagina que comienza una partida y reiniciamos sus puntos.
        web.start_game(nombre)
        # La funcion del juego termina al perder o ganar; despues volvemos al menu.
        funcion()


# Los archivos originales de record siguen siendo la fuente de las marcas.
web = ArcadeWeb({'Simon': leer_record(ARCHIVO_RECORD),
                 'Viborita': leer_record(ARCHIVO_RECORD_VIBORITA),
                 'Dino': leer_record(ARCHIVO_RECORD_DINO)},
                WIFI_SSID, WIFI_PASSWORD)

# Si detenemos el programa, finally cierra las conexiones y apaga las salidas.
try:
    menu()
finally:
    web.close()
    apagar_leds()
    silencio()


