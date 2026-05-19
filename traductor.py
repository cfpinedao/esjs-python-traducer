#!/usr/bin/env python3
"""
Traductor EsJS -> Python (ANTLR4 + Visitor).

Pipeline:
    stdin -> EsJsLexer -> EsJsParser -> parse tree -> PythonEmitter.visit() -> stdout

Para regenerar el lexer/parser despues de modificar EsJs.g4, correr:
    ./build.sh
"""
import sys
from pathlib import Path

# Cargar el codigo generado por ANTLR desde generated/
_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT / "generated"))

try:
    from antlr4 import InputStream, CommonTokenStream
    from EsJsLexer import EsJsLexer
    from EsJsParser import EsJsParser
    from EsJsVisitor import EsJsVisitor
except ImportError as e:
    sys.stderr.write(
        "Error: faltan dependencias.\n"
        "  1) Instala el runtime de Python:   pip install antlr4-python3-runtime\n"
        "     (o en Arch: sudo pacman -S python-antlr4)\n"
        "  2) Genera el parser:               ./build.sh\n"
        f"\nDetalle: {e}\n"
    )
    sys.exit(1)


# ============================================================
# Mapeos EsJS -> Python
# ============================================================

CONSOLA_METODOS = {"escribir": "print", "info": "print", "error": "print"}

MATE_METODOS = {
    "absoluto":     ("abs", None),
    "raizCuadrada": ("math.sqrt", "math"),
    "potencia":     ("math.pow", "math"),
    "maximo":       ("max", None),
    "minimo":       ("min", None),
    "redondear":    ("round", None),
    "aleatorio":    ("random.random", "random"),
    "seno":         ("math.sin", "math"),
    "coseno":       ("math.cos", "math"),
    "tangente":     ("math.tan", "math"),
    "logaritmo":    ("math.log", "math"),
    "exponencial":  ("math.exp", "math"),
}

def py_string(lex):
    """Re-envuelve un lexema de cadena (sin comillas) eligiendo delimitador seguro."""
    has_d, has_s = False, False
    i = 0
    while i < len(lex):
        c = lex[i]
        if c == "\\" and i + 1 < len(lex):
            i += 2; continue
        if c == '"': has_d = True
        elif c == "'": has_s = True
        i += 1
    if not has_d: return f'"{lex}"'
    if not has_s: return f"'{lex}'"
    out = []
    i = 0
    while i < len(lex):
        c = lex[i]
        if c == "\\" and i + 1 < len(lex):
            out.append(c + lex[i + 1]); i += 2; continue
        out.append('\\"' if c == '"' else c); i += 1
    return f'"{"".join(out)}"'


def _strip_quotes(s):
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1]
    return s


# ============================================================
# PythonEmitter
# ============================================================

class PythonEmitter(EsJsVisitor):
    def __init__(self):
        self.lines = []
        self.indent = 0
        self.imports = set()
        self.aux = set()

    # ---------- helpers ----------
    def emit(self, line):
        self.lines.append("    " * self.indent + line)

    def output(self):
        pre = []
        for imp in sorted(self.imports):
            pre.append(f"import {imp}")
        if "_EsObj" in self.aux:
            pre.append(
                "class _EsObj(dict):\n"
                "    __getattr__ = dict.__getitem__\n"
                "    __setattr__ = dict.__setitem__"
            )
        if pre:
            pre.append("")
        return "\n".join(pre + (self.lines or ["pass"]))

    def _emit_stmt_list(self, statements):
        """Visita una lista de sentencias; si esta vacia emite pass."""
        if not statements:
            self.emit("pass"); return
        ini = len(self.lines)
        for s in statements:
            self.visit(s)
        if len(self.lines) == ini:
            self.emit("pass")

    def _stmts_of(self, sentencia_ctx):
        """Si la sentencia es un bloque, retorna sus sentencias internas; si no, [la sentencia]."""
        if isinstance(sentencia_ctx, EsJsParser.StmtBloqueContext):
            return list(sentencia_ctx.bloque().sentencia())
        return [sentencia_ctx]

    # ---------- entry ----------
    def visitPrograma(self, ctx):
        for s in ctx.sentencia():
            self.visit(s)
        return None

    # ============================================================
    # SENTENCIAS (no retornan; mutan self.lines)
    # ============================================================

    def visitStmtBloque(self, ctx):
        stmts = list(ctx.bloque().sentencia())
        if not stmts:
            return
        self.emit("if True:")
        self.indent += 1
        self._emit_stmt_list(stmts)
        self.indent -= 1

    def visitStmtEmpty(self, ctx):
        pass

    def visitStmtVarDecl(self, ctx):
        decl = ctx.declVariable()
        for vi in decl.varInit():
            nombre = vi.ID().getText()
            valor = self.visit(vi.expresion()) if vi.expresion() else "None"
            self.emit(f"{nombre} = {valor}")

    def visitStmtFunDecl(self, ctx):
        df = ctx.declFuncion()
        nombre = df.ID().getText()
        params = [p.getText() for p in df.parametros().ID()]
        self.emit(f"def {nombre}({', '.join(params)}):")
        self.indent += 1
        self._emit_stmt_list(list(df.bloque().sentencia()))
        self.indent -= 1

    def visitStmtClassDecl(self, ctx):
        dc = ctx.declClase()
        ids = dc.ID()
        nombre = ids[0].getText()
        padre = ids[1].getText() if len(ids) > 1 else None
        self.emit(f"class {nombre}({padre}):" if padre else f"class {nombre}:")
        self.indent += 1
        metodos = list(dc.metodo())
        if not metodos:
            self.emit("pass")
        else:
            for m in metodos:
                self.visit(m)
        self.indent -= 1

    def visitMetodoCtor(self, ctx):
        params = [p.getText() for p in ctx.parametros().ID()]
        self.emit(f"def __init__({', '.join(['self'] + params)}):")
        self.indent += 1
        self._emit_stmt_list(list(ctx.bloque().sentencia()))
        self.indent -= 1

    def visitMetodoNormal(self, ctx):
        nombre = ctx.ID().getText()
        params = [p.getText() for p in ctx.parametros().ID()]
        self.emit(f"def {nombre}({', '.join(['self'] + params)}):")
        self.indent += 1
        self._emit_stmt_list(list(ctx.bloque().sentencia()))
        self.indent -= 1

    def visitStmtIf(self, ctx):
        self._emit_if(ctx.sentenciaSi(), keyword="if")

    def _emit_if(self, si_ctx, keyword):
        cond = self.visit(si_ctx.expresion())
        self.emit(f"{keyword} {cond}:")
        self.indent += 1
        self._emit_stmt_list(self._stmts_of(si_ctx.sentencia(0)))
        self.indent -= 1
        if si_ctx.SINO():
            else_sent = si_ctx.sentencia(1)
            if isinstance(else_sent, EsJsParser.StmtIfContext):
                self._emit_if(else_sent.sentenciaSi(), keyword="elif")
            else:
                self.emit("else:")
                self.indent += 1
                self._emit_stmt_list(self._stmts_of(else_sent))
                self.indent -= 1

    def visitStmtWhile(self, ctx):
        sm = ctx.sentenciaMientras()
        cond = self.visit(sm.expresion())
        self.emit(f"while {cond}:")
        self.indent += 1
        self._emit_stmt_list(self._stmts_of(sm.sentencia()))
        self.indent -= 1

    def visitStmtDoWhile(self, ctx):
        sh = ctx.sentenciaHacer()
        self.emit("while True:")
        self.indent += 1
        self._emit_stmt_list(self._stmts_of(sh.sentencia()))
        cond = self.visit(sh.expresion())
        self.emit(f"if not ({cond}):")
        self.indent += 1
        self.emit("break")
        self.indent -= 1
        self.indent -= 1

    def visitStmtFor(self, ctx):
        self.visit(ctx.sentenciaPara())

    def visitParaEnDe(self, ctx):
        var = ctx.ID().getText()
        it = self.visit(ctx.expresion())
        self.emit(f"for {var} in {it}:")
        self.indent += 1
        self._emit_stmt_list(self._stmts_of(ctx.sentencia()))
        self.indent -= 1

    def visitParaC(self, ctx):
        # init (declaracion o expresion suelta)
        if ctx.forInit():
            fi = ctx.forInit()
            if fi.declVariable():
                # emitir como sentencia de declaracion
                for vi in fi.declVariable().varInit():
                    nombre = vi.ID().getText()
                    valor = self.visit(vi.expresion()) if vi.expresion() else "None"
                    self.emit(f"{nombre} = {valor}")
            elif fi.expresion():
                self.emit(self.visit(fi.expresion()))
        # cond
        cond_str = self.visit(ctx.forCond().expresion()) if ctx.forCond() else "True"
        self.emit(f"while {cond_str}:")
        self.indent += 1
        self._emit_stmt_list(self._stmts_of(ctx.sentencia()))
        if ctx.forIncr():
            self.emit(self.visit(ctx.forIncr().expresion()))
        self.indent -= 1

    def visitStmtSwitch(self, ctx):
        se = ctx.sentenciaElegir()
        disc = self.visit(se.expresion())
        sw_var = f"_sw_{len(self.lines)}"
        self.emit(f"{sw_var} = {disc}")
        primero = True
        for cl in se.clausula():
            if isinstance(cl, EsJsParser.ClausulaCasoContext):
                val = self.visit(cl.expresion())
                kw = "if" if primero else "elif"
                self.emit(f"{kw} {sw_var} == {val}:")
                primero = False
            else:  # ClausulaDefecto
                self.emit("else:")
            self.indent += 1
            # ignorar 'romper' dentro del switch (cada caso ya es su rama if/elif/else)
            stmts = [s for s in cl.sentencia() if not isinstance(s, EsJsParser.StmtBreakContext)]
            self._emit_stmt_list(stmts)
            self.indent -= 1

    def visitStmtTry(self, ctx):
        si_ctx = ctx.sentenciaIntentar()
        bloques = list(si_ctx.bloque())
        try_body = bloques[0]
        catch_body = bloques[1]
        finally_body = bloques[2] if len(bloques) > 2 else None
        catch_id = si_ctx.ID().getText() if si_ctx.ID() else "_e"
        self.emit("try:")
        self.indent += 1
        self._emit_stmt_list(list(try_body.sentencia()))
        self.indent -= 1
        self.emit(f"except Exception as {catch_id}:")
        self.indent += 1
        self._emit_stmt_list(list(catch_body.sentencia()))
        self.indent -= 1
        if finally_body is not None:
            self.emit("finally:")
            self.indent += 1
            self._emit_stmt_list(list(finally_body.sentencia()))
            self.indent -= 1

    def visitStmtBreak(self, ctx):
        self.emit("break")

    def visitStmtContinue(self, ctx):
        self.emit("continue")

    def visitStmtReturn(self, ctx):
        if ctx.expresion():
            self.emit(f"return {self.visit(ctx.expresion())}")
        else:
            self.emit("return")

    def visitStmtThrow(self, ctx):
        self.emit(f"raise {self.visit(ctx.expresion())}")

    def visitStmtExpr(self, ctx):
        self.emit(self.visit(ctx.expresion()))

    # ============================================================
    # EXPRESIONES (retornan str con Python equivalente)
    # ============================================================

    # ----- postfijo -----
    def visitExprMember(self, ctx):
        obj_ctx = ctx.expresion()
        name = ctx.memberName().getText()
        if isinstance(obj_ctx, EsJsParser.ExprConsolaContext) and name in CONSOLA_METODOS:
            return CONSOLA_METODOS[name]
        if isinstance(obj_ctx, EsJsParser.ExprMateContext) and name in MATE_METODOS:
            dest, imp = MATE_METODOS[name]
            if imp: self.imports.add(imp)
            return dest
        if name == "longitud":
            return f"len({self.visit(obj_ctx)})"
        return f"{self.visit(obj_ctx)}.{name}"

    def visitExprIndex(self, ctx):
        return f"{self.visit(ctx.expresion(0))}[{self.visit(ctx.expresion(1))}]"

    def visitExprCall(self, ctx):
        callee_ctx = ctx.expresion()
        args = ctx.argumentos()
        args_str = ", ".join(self.visit(a) for a in args.expresion()) if args else ""
        # caso especial: super(args) -> super().__init__(args)
        if isinstance(callee_ctx, EsJsParser.ExprSuperContext):
            return f"super().__init__({args_str})"
        return f"{self.visit(callee_ctx)}({args_str})"

    def visitExprPostfix(self, ctx):
        t = self.visit(ctx.expresion())
        delta = "+ 1" if ctx.op.text == "++" else "- 1"
        return f"({t} := {t} {delta})"

    # ----- unario -----
    def visitExprUnary(self, ctx):
        op = ctx.op.text
        operand = self.visit(ctx.expresion())
        if op == "!":
            return f"(not {operand})"
        if op in ("++", "--"):
            delta = "+ 1" if op == "++" else "- 1"
            return f"({operand} := {operand} {delta})"
        return f"({op}{operand})"

    def visitExprTypeOf(self, ctx):
        return f"type({self.visit(ctx.expresion())}).__name__"

    def visitExprDelete(self, ctx):
        return f"({self.visit(ctx.expresion())} := None)"

    def visitExprNew(self, ctx):
        sub_ctx = ctx.expresion()
        sub_str = self.visit(sub_ctx)
        # Si el operando ya es una llamada (Call), tiene parens y args -> usar como esta.
        # Si es un Id simple/Member, agregar () para invocar el constructor.
        if isinstance(sub_ctx, EsJsParser.ExprCallContext):
            return sub_str
        return f"{sub_str}()"

    # ----- binarios -----
    def _bin(self, ctx, op_text):
        return f"({self.visit(ctx.expresion(0))} {op_text} {self.visit(ctx.expresion(1))})"

    def visitExprPow(self, ctx):  return self._bin(ctx, "**")
    def visitExprMul(self, ctx):  return self._bin(ctx, ctx.op.text)
    def visitExprAdd(self, ctx):  return self._bin(ctx, ctx.op.text)
    def visitExprComp(self, ctx): return self._bin(ctx, ctx.op.text)
    def visitExprAnd(self, ctx):  return self._bin(ctx, "and")
    def visitExprOr(self, ctx):   return self._bin(ctx, "or")

    def visitExprEq(self, ctx):
        op = ctx.op.text
        py_op = "==" if op in ("==", "===") else "!="
        return self._bin(ctx, py_op)

    def visitExprInstanceOf(self, ctx):
        l = self.visit(ctx.expresion(0))
        r = self.visit(ctx.expresion(1))
        return f"isinstance({l}, {r})"

    def visitExprTernary(self, ctx):
        cond = self.visit(ctx.expresion(0))
        then = self.visit(ctx.expresion(1))
        els  = self.visit(ctx.expresion(2))
        return f"({then} if {cond} else {els})"

    def visitExprAssign(self, ctx):
        target = self.visit(ctx.expresion(0))
        value  = self.visit(ctx.expresion(1))
        return f"{target} {ctx.op.text} {value}"

    # ----- primarios -----
    def visitExprArrow(self, ctx):
        params = [tok.getText() for tok in ctx.ID()]
        body_ctx = ctx.arrowBody()
        # arrowBody : bloque | expresion
        if body_ctx.bloque():
            return f"(lambda {', '.join(params)}: None)  # cuerpo de flecha en bloque no soportado"
        return f"(lambda {', '.join(params)}: {self.visit(body_ctx.expresion())})"

    def visitExprFunExpr(self, ctx):
        # funcion anonima en posicion de expresion: hoist como def antes del uso
        nombre = ctx.ID().getText() if ctx.ID() else f"_anon_{len(self.lines)}"
        params = [p.getText() for p in ctx.parametros().ID()]
        self.emit(f"def {nombre}({', '.join(params)}):")
        self.indent += 1
        self._emit_stmt_list(list(ctx.bloque().sentencia()))
        self.indent -= 1
        return nombre

    def visitExprParen(self, ctx):
        return f"({self.visit(ctx.expresion())})"

    def visitExprArray(self, ctx):
        elems = [self.visit(e) for e in ctx.expresion()]
        return f"[{', '.join(elems)}]"

    def visitExprObject(self, ctx):
        self.aux.add("_EsObj")
        items = [self.visit(p) for p in ctx.propiedad()]
        return f"_EsObj({{{', '.join(items)}}})"

    def visitPropConValor(self, ctx):
        # (ID | STR | NUM) ':' expresion
        if ctx.ID():
            key = f'"{ctx.ID().getText()}"'
        elif ctx.STR():
            key = py_string(_strip_quotes(ctx.STR().getText()))
        else:  # NUM
            key = ctx.NUM().getText()
        return f"{key}: {self.visit(ctx.expresion())}"

    def visitPropShorthand(self, ctx):
        name = ctx.ID().getText()
        return f'"{name}": {name}'

    # ----- literales y nombres -----
    def visitExprNum(self, ctx):    return ctx.NUM().getText()
    def visitExprStr(self, ctx):    return py_string(_strip_quotes(ctx.STR().getText()))
    def visitExprTrue(self, ctx):   return "True"
    def visitExprFalse(self, ctx):  return "False"
    def visitExprNull(self, ctx):   return "None"
    def visitExprUndef(self, ctx):  return "None"
    def visitExprInf(self, ctx):    return "float('inf')"
    def visitExprNaN(self, ctx):    return "float('nan')"
    def visitExprThis(self, ctx):   return "self"
    def visitExprSuper(self, ctx):  return "super()"
    def visitExprConsola(self, ctx):return "consola"     # solo si aparece "pelado"
    def visitExprMate(self, ctx):   return "Mate"        # idem

    def visitExprId(self, ctx):
        name = ctx.ID().getText()
        return RESERVADA_COMO_ID.get(name, name)


# ============================================================
# MAIN
# ============================================================

def traducir(codigo: str) -> str:
    stream = InputStream(codigo)
    lexer = EsJsLexer(stream)
    tokens = CommonTokenStream(lexer)
    parser = EsJsParser(tokens)
    tree = parser.programa()
    emitter = PythonEmitter()
    emitter.visit(tree)
    return emitter.output()


def main():
    print(traducir(sys.stdin.read()))


if __name__ == "__main__":
    main()
