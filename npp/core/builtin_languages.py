"""Built-in (non-user) language definitions for languages QScintilla cannot lex.

Languages that QScintilla ships a lexer for live in
:mod:`npp.ui.editor.LexerRegistry`; this module holds the *few* built-in
languages the editor wants to highlight that have no stock lexer, described
declaratively as a :class:`~npp.core.udl.UdlDefinition` and rendered through
:class:`~npp.ui.udl_lexer.UdlLexer` (the same machinery as user-defined
languages).  It is the first slice of the P2-5 "no stock lexer" alignment;
more languages are added here as they are ported.
"""
from __future__ import annotations

from .udl import UdlDefinition

#: Dockerfile instructions (case-insensitive, conventionally uppercase).
#: Mirrors the instruction set the upstream Dockerfile lexer would recognise.
DOCKERFILE_KEYWORDS: list[str] = [
    "FROM",
    "RUN",
    "CMD",
    "LABEL",
    "MAINTAINER",
    "EXPOSE",
    "ENV",
    "ADD",
    "COPY",
    "ENTRYPOINT",
    "VOLUME",
    "USER",
    "WORKDIR",
    "ARG",
    "ONBUILD",
    "STOPSIGNAL",
    "HEALTHCHECK",
    "SHELL",
]

#: Built-in Dockerfile language (no QScintilla stock lexer exists for it).
DOCKERFILE_UDL: UdlDefinition = UdlDefinition(
    id="udl.dockerfile",
    name="Dockerfile",
    extensions=["dockerfile"],
    keywords=DOCKERFILE_KEYWORDS,
    line_comment="#",
    case_sensitive=False,
    theme_aware=True,
)

#: Go reserved keywords (25) + predeclared types (25) + predeclared constants /
#: built-in functions.  Case-sensitive, ``//`` line comments, ``/* */`` block
#: comments.
GO_KEYWORDS: list[str] = [
    # reserved keywords
    "break", "case", "chan", "const", "continue", "default", "defer", "else",
    "fallthrough", "for", "func", "go", "goto", "if", "import", "interface",
    "map", "package", "range", "return", "select", "struct", "switch", "type",
    "var",
    # predeclared types
    "bool", "byte", "complex64", "complex128", "error", "float32", "float64",
    "int", "int8", "int16", "int32", "int64", "rune", "string", "uint",
    "uint8", "uint16", "uint32", "uint64", "uintptr",
    # predeclared constants / built-in functions
    "true", "false", "iota", "nil", "append", "cap", "clear", "close",
    "complex", "copy", "delete", "imag", "len", "make", "max", "min", "new",
    "panic", "print", "println", "real", "recover",
]

GO_UDL: UdlDefinition = UdlDefinition(
    id="udl.go",
    name="Go",
    extensions=["go"],
    keywords=GO_KEYWORDS,
    line_comment="//",
    block_comment_start="/*",
    block_comment_end="*/",
    case_sensitive=True,
    theme_aware=True,
)

#: Rust strict + 2018 + reserved keywords, plus the most common prelude types /
#: values.  Case-sensitive (``self`` vs ``Self`` are distinct keywords).
RUST_KEYWORDS: list[str] = [
    # strict keywords
    "as", "break", "const", "continue", "crate", "else", "enum", "extern",
    "false", "fn", "for", "if", "impl", "in", "let", "loop", "match", "mod",
    "move", "mut", "pub", "ref", "return", "self", "Self", "static", "struct",
    "super", "trait", "true", "type", "unsafe", "use", "where", "while",
    # 2018 edition
    "async", "await", "dyn",
    # reserved keywords
    "abstract", "become", "box", "do", "final", "macro", "override", "priv",
    "typeof", "unsized", "virtual", "yield",
    # weak keywords
    "try", "union",
    # common prelude types / values
    "bool", "char", "str", "String", "Vec", "Option", "Result", "Some", "None",
    "Ok", "Err", "i8", "i16", "i32", "i64", "i128", "isize", "u8", "u16",
    "u32", "u64", "u128", "usize", "f32", "f64",
]

RUST_UDL: UdlDefinition = UdlDefinition(
    id="udl.rust",
    name="Rust",
    extensions=["rs"],
    keywords=RUST_KEYWORDS,
    line_comment="//",
    block_comment_start="/*",
    block_comment_end="*/",
    case_sensitive=True,
    theme_aware=True,
)

# --------------------------------------------------------------------------
# P2-5 second slice: 12 more languages with no QScintilla stock lexer.
# Keywords are the word-only subset of the matching ``langs.model.xml``
# ``instre1`` group (types/preprocessor operators and symbol-bearing scheme /
# lisp identifiers are out of scope for the word-based tokenizer -- see the
# KB261228 spec's limitations section).  json5 / registry have no keyword
# group in the model, so they are deliberately keyword-free (strings +
# comments only), matching upstream.
# --------------------------------------------------------------------------

ACTIONSCRIPT_KEYWORDS: list[str] = [
    "add", "for", "lt", "tellTarget", "and", "function",
    "ne", "this", "break", "ge", "new", "typeof",
    "continue", "gt", "not", "var", "delete", "if",
    "on", "void", "do", "ifFrameLoaded", "onClipEvent", "while",
    "else", "in", "or", "with", "eq", "le",
    "return", "instanceof", "case", "default", "switch",
]

ASP_KEYWORDS: list[str] = [
    "addhandler", "addressof", "andalso", "alias", "and", "ansi",
    "as", "assembly", "attribute", "auto", "begin", "boolean",
    "byref", "byte", "byval", "call", "case", "catch",
    "cbool", "cbyte", "cchar", "cdate", "cdec", "cdbl",
    "char", "cint", "class", "clng", "cobj", "compare",
    "const", "continue", "cshort", "csng", "cstr", "ctype",
    "currency", "date", "decimal", "declare", "default", "delegate",
    "dim", "do", "double", "each", "else", "elseif",
    "end", "enum", "erase", "error", "event", "exit",
    "explicit", "false", "finally", "for", "friend", "function",
    "get", "gettype", "global", "gosub", "goto", "handles",
    "if", "implement", "implements", "imports", "in", "inherits",
    "integer", "interface", "is", "let", "lib", "like",
    "load", "long", "loop", "lset", "me", "mid",
    "mod", "module", "mustinherit", "mustoverride", "mybase", "myclass",
    "namespace", "new", "next", "not", "nothing", "notinheritable",
    "notoverridable", "object", "on", "option", "optional", "or",
    "orelse", "overloads", "overridable", "overrides", "paramarray", "preserve",
    "private", "property", "protected", "public", "raiseevent", "readonly",
    "redim", "rem", "removehandler", "rset", "resume", "return",
    "select", "set", "shadows", "shared", "short", "single",
    "static", "step", "stop", "string", "structure", "sub",
    "synclock", "then", "throw", "to", "true", "try",
    "type", "typeof", "unload", "unicode", "until", "variant",
    "wend", "when", "while", "with", "withevents", "writeonly",
    "xor",
]

ERLANG_KEYWORDS: list[str] = [
    "after", "and", "andalso", "band", "begin", "bnot",
    "bor", "bsl", "bsr", "bxor", "case", "catch",
    "cond", "div", "end", "fun", "if", "let",
    "not", "of", "or", "orelse", "query", "receive",
    "rem", "try", "when", "xor",
]

#: Java keywords; reused by ``jsp`` (upstream JSP is Java embedded in HTML and
#: shares the Java lexer's keyword set).
JAVA_KEYWORDS: list[str] = [
    "instanceof", "assert", "if", "else", "switch", "case",
    "default", "break", "goto", "return", "for", "while",
    "do", "continue", "new", "throw", "throws", "try",
    "catch", "finally", "this", "super", "extends", "implements",
    "permits", "import", "true", "false", "null",
]

LISP_KEYWORDS: list[str] = [
    "not", "defun", "princ", "eval", "apply", "funcall",
    "quote", "identity", "function", "complement", "backquote", "lambda",
    "set", "setq", "setf", "defmacro", "gensym", "make",
    "symbol", "intern", "name", "value", "plist", "get",
    "getf", "putprop", "remprop", "hash", "array", "aref",
    "car", "cdr", "caar", "cadr", "cdar", "cddr",
    "caaar", "caadr", "cadar", "caddr", "cdaar", "cdadr",
    "cddar", "cdddr", "caaaar", "caaadr", "caadar", "caaddr",
    "cadaar", "cadadr", "caddar", "cadddr", "cdaaar", "cdaadr",
    "cdadar", "cdaddr", "cddaar", "cddadr", "cdddar", "cddddr",
    "cons", "list", "append", "reverse", "last", "nth",
    "nthcdr", "member", "assoc", "subst", "sublis", "nsubst",
    "nsublis", "remove", "length", "mapc", "mapcar", "mapl",
    "maplist", "mapcan", "mapcon", "rplaca", "rplacd", "nconc",
    "delete", "atom", "symbolp", "numberp", "boundp", "null",
    "listp", "consp", "minusp", "zerop", "plusp", "evenp",
    "oddp", "eq", "eql", "equal", "cond", "case",
    "and", "or", "let", "l", "if", "prog",
    "prog1", "prog2", "progn", "go", "return", "do",
    "dolist", "dotimes", "catch", "throw", "error", "cerror",
    "break", "continue", "errset", "baktrace", "evalhook", "truncate",
    "float", "rem", "min", "max", "abs", "sin",
    "cos", "tan", "expt", "exp", "sqrt", "random",
    "logand", "logior", "logxor", "lognot", "bignums", "logeqv",
    "lognand", "lognor", "logorc2", "logtest", "logbitp", "logcount",
    "integer", "nil",
]

PHP_KEYWORDS: list[str] = [
    "__halt_compiler", "abstract", "and", "array", "as", "bool",
    "break", "callable", "case", "catch", "class", "clone",
    "const", "continue", "declare", "default", "die", "do",
    "echo", "else", "elseif", "empty", "enddeclare", "endfor",
    "endforeach", "endif", "endswitch", "endwhile", "enum", "eval",
    "exit", "extends", "false", "final", "finally", "float",
    "fn", "for", "foreach", "from", "function", "global",
    "goto", "if", "implements", "include", "include_once", "instanceof",
    "insteadof", "int", "interface", "isset", "iterable", "list",
    "match", "mixed", "namespace", "never", "new", "null",
    "numeric", "object", "or", "print", "private", "protected",
    "public", "readonly", "require", "require_once", "resource", "return",
    "static", "string", "switch", "throw", "trait", "true",
    "try", "unset", "use", "var", "void", "while",
    "xor", "yield",
]

POWERSHELL_KEYWORDS: list[str] = [
    "begin", "break", "catch", "class", "continue", "data",
    "do", "dynamicparam", "else", "elseif", "end", "enum",
    "exit", "filter", "finally", "for", "foreach", "function",
    "hidden", "if", "in", "inlinescript", "parallel", "param",
    "process", "return", "sequence", "static", "switch", "throw",
    "trap", "try", "until", "using", "while", "workflow",
]

SCHEME_KEYWORDS: list[str] = [
    "abs", "acos", "and", "angle", "append", "apply",
    "asin", "assoc", "assq", "assv", "atan", "begin",
    "caar", "cadr", "car", "cdr", "cdar", "cddr",
    "caaar", "caadr", "cadar", "caddr", "cdaar", "cdadr",
    "cddar", "cdddr", "caaaar", "caaadr", "caadar", "caaddr",
    "cadaar", "cadadr", "caddar", "cadddr", "cdaaar", "cdaadr",
    "cdadar", "cdaddr", "cddaar", "cddadr", "cdddar", "cddddr",
    "case", "ceiling", "cond", "cons", "cos", "define",
    "delay", "denominator", "display", "do", "else", "eval",
    "exp", "expt", "floor", "force", "gcd", "if",
    "lambda", "lcm", "length", "let", "letrec", "list",
    "load", "log", "magnitude", "map", "max", "member",
    "memq", "memv", "min", "modulo", "newline", "not",
    "numerator", "or", "quasiquote", "quote", "quotient", "rationalize",
    "read", "remainder", "reverse", "round", "sin", "sqrt",
    "string", "substring", "truncate", "unquote", "values", "vector",
    "write",
]

TOML_KEYWORDS: list[str] = [
    "false", "inf", "nan", "true",
]

VB_KEYWORDS: list[str] = [
    "addhandler", "addressof", "aggregate", "alias", "and", "andalso",
    "ansi", "as", "assembly", "async", "attribute", "auto",
    "await", "begin", "binary", "boolean", "by", "byref",
    "byte", "byval", "call", "case", "catch", "cbool",
    "cbyte", "cchar", "ccur", "cdate", "cdbl", "cdec",
    "char", "cint", "class", "clng", "clnglng", "clngptr",
    "cobj", "compare", "const", "continue", "csbyte", "cshort",
    "csng", "cstr", "ctype", "cuint", "culng", "currency",
    "cushort", "custom", "cvar", "date", "decimal", "declare",
    "default", "defbool", "defbyte", "defcur", "defdate", "defdbl",
    "defdec", "defint", "deflng", "deflnglng", "deflngptr", "defobj",
    "defsng", "defstr", "defvar", "delegate", "dim", "directcast",
    "distinct", "do", "double", "each", "else", "elseif",
    "end", "endif", "enum", "equals", "erase", "error",
    "event", "exit", "explicit", "false", "finally", "for",
    "friend", "from", "function", "get", "gettype", "global",
    "gosub", "goto", "group", "handles", "if", "implement",
    "implements", "imports", "in", "inherits", "integer", "interface",
    "into", "is", "isfalse", "isnot", "istrue", "iterator",
    "join", "key", "let", "lib", "like", "load",
    "long", "longlong", "longptr", "loop", "lset", "me",
    "mid", "mod", "module", "mustinherit", "mustoverride", "mybase",
    "myclass", "namespace", "narrowing", "new", "next", "not",
    "nothing", "notinheritable", "notoverridable", "object", "of", "off",
    "on", "operator", "option", "optional", "or", "order",
    "orelse", "out", "overloads", "overridable", "overrides", "paramarray",
    "partial", "preserve", "private", "property", "protected", "ptrsafe",
    "public", "raiseevent", "readonly", "redim", "rem", "removehandler",
    "resume", "return", "rset", "sbyte", "select", "set",
    "shadows", "shared", "short", "single", "skip", "static",
    "step", "stop", "strict", "string", "structure", "sub",
    "synclock", "take", "text", "then", "throw", "to",
    "true", "try", "trycast", "type", "typeof", "uinteger",
    "ulong", "unicode", "unload", "until", "ushort", "using",
    "variant", "vbarray", "vbboolean", "vbbyte", "vbcurrency", "vbdataobject",
    "vbdate", "vbdecimal", "vbdouble", "vbempty", "vberror", "vbinteger",
    "vblong", "vblonglong", "vbnull", "vbobject", "vbsingle", "vbuserdefinedtype",
    "vbvariant", "wend", "when", "where", "while", "widening",
    "with", "withevents", "writeonly", "xor", "yield",
]


def _udl(language_id: str, name: str, extensions: list[str],
         keywords: list[str], line_comment: str, *,
         block_comment_start: str = "", block_comment_end: str = "",
         case_sensitive: bool = True, field_style: bool = False,
         field_separators: str = "=", section_style: bool = False) -> UdlDefinition:
    """Build a built-in UDL definition with the conventional id.

    Built-in languages are theme-aware by default: their colours follow the
    active skin (mapped in ``npp/ui/theme.py``) instead of fixed values.
    """
    return UdlDefinition(
        id=f"udl.{language_id}",
        name=name,
        extensions=list(extensions),
        keywords=list(keywords),
        line_comment=line_comment,
        block_comment_start=block_comment_start,
        block_comment_end=block_comment_end,
        case_sensitive=case_sensitive,
        theme_aware=True,
        field_style=field_style,
        field_separators=field_separators,
        section_style=section_style,
    )


ACTIONSCRIPT_UDL = _udl("actionscript", "ActionScript", ["as", "mx"],
                        ACTIONSCRIPT_KEYWORDS, "//",
                        block_comment_start="/*", block_comment_end="*/")
ASP_UDL = _udl("asp", "ASP", ["asp", "aspx"], ASP_KEYWORDS, "'",
               case_sensitive=False)
ERLANG_UDL = _udl("erlang", "Erlang", ["erl", "hrl"], ERLANG_KEYWORDS, "%")
JSON5_UDL = _udl("json5", "JSON5", ["json5", "jsonc"], [], "//",
                 block_comment_start="/*", block_comment_end="*/")
JSP_UDL = _udl("jsp", "JSP", ["jsp"], JAVA_KEYWORDS, "//",
               block_comment_start="/*", block_comment_end="*/")
LISP_UDL = _udl("lisp", "Lisp", ["lsp", "lisp"], LISP_KEYWORDS, ";",
                case_sensitive=False)
PHP_UDL = _udl("php", "PHP", ["php", "php3", "php4", "php5", "phps", "phpt",
                              "phtml"], PHP_KEYWORDS, "//",
               block_comment_start="/*", block_comment_end="*/")
POWERSHELL_UDL = _udl("powershell", "PowerShell", ["ps1", "psm1", "psd1"],
                      POWERSHELL_KEYWORDS, "#",
                      block_comment_start="<#", block_comment_end="#>",
                      case_sensitive=False)
REGISTRY_UDL = _udl("registry", "Registry", ["reg"], [], ";;",
                    case_sensitive=False)
SCHEME_UDL = _udl("scheme", "Scheme", ["scm", "smd", "ss"], SCHEME_KEYWORDS,
                  ";", case_sensitive=False)
TOML_UDL = _udl("toml", "TOML", ["toml"], TOML_KEYWORDS, "#",
                field_style=True, section_style=True)
VB_UDL = _udl("vb", "VB", ["vb", "vba", "vbs"], VB_KEYWORDS, "'",
              case_sensitive=False)

#: language id -> built-in UDL definition.
BUILTIN_UDL: dict[str, UdlDefinition] = {
    "dockerfile": DOCKERFILE_UDL,
    "go": GO_UDL,
    "rust": RUST_UDL,
    "actionscript": ACTIONSCRIPT_UDL,
    "asp": ASP_UDL,
    "erlang": ERLANG_UDL,
    "json5": JSON5_UDL,
    "jsp": JSP_UDL,
    "lisp": LISP_UDL,
    "php": PHP_UDL,
    "powershell": POWERSHELL_UDL,
    "registry": REGISTRY_UDL,
    "scheme": SCHEME_UDL,
    "toml": TOML_UDL,
    "vb": VB_UDL,
}


def builtin_udl_definition(language_id: str | None) -> UdlDefinition | None:
    """The built-in UDL definition for *language_id*, or ``None``."""
    if not language_id:
        return None
    return BUILTIN_UDL.get(language_id.lower())
