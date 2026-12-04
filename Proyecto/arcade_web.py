# Servidor HTTP cooperativo y estadisticas persistentes para Mini Arcade.
# No utiliza otro nucleo, hilos ni los GPIO de los juegos.
import socket
import json
import os
from time import ticks_ms, ticks_diff

try:
    import network
except ImportError:
    network = None

JUEGOS = ('Simon', 'Viborita', 'Dino')
ARCHIVO = 'estadisticas_arcade.json'
HTML = 'index.html'


def _cargar():
    datos = {g: {'intentos': 0, 'ultimo': None, 'acumulado': 0} for g in JUEGOS}
    try:
        with open(ARCHIVO) as f:
            guardado = json.load(f)
        for g in JUEGOS:
            d = guardado.get(g, {})
            n = int(d.get('intentos', 0))
            suma = int(d.get('acumulado', 0))
            ultimo = d.get('ultimo')
            if n >= 0 and suma >= 0 and (ultimo is None or isinstance(ultimo, int) and ultimo >= 0):
                datos[g] = {'intentos': n, 'ultimo': ultimo, 'acumulado': suma}
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return datos


def _guardar(datos):
    # LittleFS permite reemplazar el archivo con rename; no borrar el original.
    temporal = ARCHIVO + '.tmp'
    try:
        with open(temporal, 'w') as f:
            json.dump(datos, f)
        os.rename(temporal, ARCHIVO)
        return True
    except OSError as exc:
        print('No se guardaron las estadisticas:', exc)
        return False


class ArcadeWeb:
    def __init__(self, records, ssid=None, password=None):
        self.records = records.copy()
        self.stats = _cargar()
        self.guardado = True
        self.pantalla = 'Menu'
        self.juego = None
        self.puntos = 0
        self.ssid = ssid
        self.password = password
        self.wlan = None
        self.ip = None
        self.server = None
        self.client = None
        self.rx = b''
        self.tx = None
        self.offset = 0
        self.requests = 0
        self.last_service = ticks_ms()
        self.last_wifi = ticks_ms()
        self.last_attempt = None
        self.client_since = 0
        if network is None or not ssid or ssid == 'TU_RED_WIFI':
            print('Wi-Fi sin configurar; arcade disponible sin red.')
            return
        try:
            try:
                self.wlan = network.WLAN(network.WLAN.IF_STA)
            except AttributeError:
                self.wlan = network.WLAN(network.STA_IF)
            self.wlan.active(True)
            self._wifi(ticks_ms())
        except Exception as exc:
            print('Wi-Fi no disponible:', exc)
            self.wlan = None

    def start_game(self, juego):
        self.juego = juego
        self.pantalla = juego
        self.puntos = 0

    def update_score(self, puntos):
        self.puntos = puntos

    def finish(self, juego, puntos):
        self.records[juego] = max(self.records[juego], puntos)
        d = self.stats[juego]
        d['intentos'] += 1
        d['ultimo'] = puntos
        d['acumulado'] += puntos
        self.guardado = _guardar(self.stats)
        self.juego = None
        self.puntos = puntos
        self.pantalla = 'Resultado: ' + juego

    def set_screen(self, pantalla):
        self.pantalla = pantalla
        self.juego = None
        self.puntos = 0

    def status(self):
        juegos = {}
        for g in JUEGOS:
            d = self.stats[g]
            n = d['intentos']
            juegos[g] = {'record': self.records[g], 'intentos': n,
                         'ultimo': d['ultimo'],
                         'promedio': round(d['acumulado'] / n, 1) if n else None}
        return {'ip': self.ip, 'pantalla': self.pantalla,
                'juego_activo': self.juego, 'puntos_actuales': self.puntos if self.juego else None,
                'partidas_totales': sum(self.stats[g]['intentos'] for g in JUEGOS),
                'requests': self.requests, 'guardado': self.guardado, 'juegos': juegos}

    def _close_client(self):
        if self.client is not None:
            try:
                self.client.close()
            except OSError:
                pass
        self.client = None
        self.rx = b''
        self.tx = None
        self.offset = 0

    def close(self):
        self._close_client()
        if self.server is not None:
            try:
                self.server.close()
            except OSError:
                pass
        self.server = None
        self.ip = None

    def _wifi(self, now):
        if self.wlan.isconnected():
            ip = self.wlan.ifconfig()[0]
            if self.server is None or self.ip != ip:
                self.close()
                s = socket.socket()
                try:
                    try:
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    except (OSError, AttributeError):
                        pass
                    s.bind(('0.0.0.0', 80))
                    s.listen(4)
                    s.setblocking(False)
                except Exception:
                    s.close()
                    raise
                self.server = s
                self.ip = ip
                print('Mini Arcade Wi-Fi: http://{}/'.format(ip))
        else:
            if self.server is not None:
                self.close()
            # No reiniciar una conexion en medio de una partida.
            if self.juego is None and (self.last_attempt is None or ticks_diff(now, self.last_attempt) >= 20000):
                self.last_attempt = now
                print('Conectando Wi-Fi:', self.ssid)
                try:
                    self.wlan.disconnect()
                except OSError:
                    pass
                self.wlan.connect(self.ssid, self.password or '')

    def route(self, method, target):
        if method != 'GET':
            return '405 Method Not Allowed', 'text/plain', b'Solo GET'
        path = target.split('?', 1)[0]
        if path == '/favicon.ico':
            return '204 No Content', 'text/plain', b''
        if path == '/api/status':
            return '200 OK', 'application/json', json.dumps(self.status()).encode()
        if path == '/':
            try:
                with open(HTML, 'rb') as f:
                    return '200 OK', 'text/html; charset=utf-8', f.read()
            except OSError:
                return '503 Service Unavailable', 'text/plain', b'Falta index.html en la Pico.'
        return '404 Not Found', 'text/plain', b'Ruta no encontrada'

    def _response(self, status, content_type, body):
        header = ('HTTP/1.1 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\n'
                  'Connection: close\r\nCache-Control: no-store\r\n\r\n').format(status, content_type, len(body)).encode()
        self.tx = (header, body)
        self.offset = 0
        self.rx = b''

    @staticmethod
    def _would_block(exc):
        return bool(exc.args) and exc.args[0] in (11, 35, 10035, 110)

    def _http(self, now):
        if self.client is None:
            try:
                client, remote = self.server.accept()
            except OSError as exc:
                if not self._would_block(exc):
                    raise
                return
            self.client = client
            client.setblocking(False)
            self.client_since = now
        if ticks_diff(now, self.client_since) >= 3000:
            self._close_client()
            return
        try:
            if self.tx is None:
                data = self.client.recv(512)
                if not data:
                    self._close_client()
                    return
                self.rx += data
                if len(self.rx) > 4096:
                    self._response('431 Request Header Fields Too Large', 'text/plain', b'Peticion demasiado larga')
                elif b'\r\n\r\n' in self.rx:
                    try:
                        parts = self.rx.split(b'\r\n', 1)[0].decode().split()
                        if len(parts) != 3:
                            raise ValueError('HTTP')
                        self.requests += 1
                        self._response(*self.route(parts[0], parts[1]))
                    except (ValueError, UnicodeError):
                        self._response('400 Bad Request', 'text/plain', b'Peticion incorrecta')
            else:
                # Una operacion pequena por turno, sin bloquear el juego.
                header, body = self.tx
                offset = self.offset
                if offset < len(header):
                    bloque = header[offset:]
                else:
                    pos = offset - len(header)
                    bloque = body[pos:pos + 1024]
                if bloque:
                    enviados = self.client.send(bloque)
                    if not enviados:
                        self._close_client()
                        return
                    self.offset += enviados
                if self.offset >= len(header) + len(body):
                    self._close_client()
        except OSError as exc:
            if not self._would_block(exc):
                self._close_client()

    def service(self):
        if self.wlan is None:
            return
        now = ticks_ms()
        if ticks_diff(now, self.last_service) < 15:
            return
        self.last_service = now
        if ticks_diff(now, self.last_wifi) >= 1000:
            self.last_wifi = now
            try:
                self._wifi(now)
            except Exception as exc:
                print('Wi-Fi:', exc)
                self.close()
        if self.server is not None:
            try:
                self._http(now)
            except Exception as exc:
                print('HTTP:', exc)
                self._close_client()

