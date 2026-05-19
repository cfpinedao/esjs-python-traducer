# esjs-python-traducer

Traductor de **EsJS** a **Python** usando ANTLR4.

Pipeline:
```
codigo.esjs  ->  EsJsLexer  ->  EsJsParser  ->  parse tree  ->  PythonEmitter (visitor)  ->  codigo.py
```

## Requisitos

Necesitas dos cosas:

1. **ANTLR4 (herramienta Java)** que genera el lexer/parser de Python desde `EsJs.g4`.
2. **antlr4-python3-runtime** que importan los archivos generados al ejecutar.

### En Arch Linux

```bash
sudo pacman -S antlr4 python-antlr4
```

### Alternativa con pip (cualquier distro)

```bash
pip install --user antlr4-tools antlr4-python3-runtime
```

Verifica:
```bash
antlr4 -version          # debe imprimir "ANTLR Parser Generator Version 4.x"
python3 -c "import antlr4"   # no debe dar error
```

## Estructura

```
esjs-python-traducer/
├── EsJs.g4               # gramática
├── traductor.py          # main + visitor (PythonEmitter)
├── build.sh              # regenera el parser desde EsJs.g4
├── generated/            # SALIDA de ANTLR (regenerable, no editar)
│   ├── __init__.py
│   ├── EsJsLexer.py
│   ├── EsJsParser.py
│   ├── EsJsVisitor.py
│   └── EsJsListener.py
└── ejemplos/             # programas EsJS de prueba
    ├── hola.esjs
    └── completo.esjs
```

## Uso

```bash
# 1) Generar el parser (una vez, o cada vez que cambia EsJs.g4)
./build.sh

# 2) Traducir un programa
python3 traductor.py < ejemplos/hola.esjs

# 3) Traducir y ejecutar de inmediato
python3 traductor.py < ejemplos/hola.esjs | python3
```

## Alcance del lenguaje soportado

- Variables: `const`, `mut`, `var`
- Operadores aritméticos, lógicos, comparación, ternario, asignación compuesta, `**`, `++`/`--`
- Control de flujo: `si`/`sino`, `mientras`, `hacer ... mientras`, `para` (C-style y `en`/`de`), `elegir`/`caso`/`porDefecto`
- Funciones (con `funcion`, anónimas, flecha)
- Clases con `extiende`, `constructor`, `super`, `this`
- `intentar`/`capturar`/`finalmente`/`lanzar`
- Literales: arreglos `[...]`, objetos `{a: 1}` (envueltos en `_EsObj` para soportar acceso `.`)
- Builtins: `consola.escribir` → `print`, `Mate.X` → `math.X`, `absoluto` → `abs`, `tipoDe` → `type(...).__name__`, `instanciaDe` → `isinstance`

## Limitaciones conocidas

- Flecha con cuerpo en bloque `(x) => { ... }`: se emite comentario, no equivalente Python natural (lambdas son una sola expresión)
- `++`/`--` en posición de expresión: walrus `:=` (no es semánticamente idéntico al post-increment de JS)
- `eliminar x`: aproximación `(x := None)`
- No implementa hoisting: las funciones deben declararse antes de su primer uso
