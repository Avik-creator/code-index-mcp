"""Registry of supported Tree-sitter languages."""

from indexer.languages.specs import LanguageSpec


SUPPORTED_LANGUAGE_SPECS = (
    LanguageSpec(
        name="python",
        extensions=(".py",),
        module_name="tree_sitter_python",
    ),
    LanguageSpec(
        name="javascript",
        extensions=(".js", ".mjs", ".cjs", ".jsx"),
        module_name="tree_sitter_javascript",
    ),
    LanguageSpec(
        name="typescript",
        extensions=(".ts",),
        module_name="tree_sitter_typescript",
        language_fn="language_typescript",
        query_attr=None,
        query_file="typescript.scm",
    ),
    LanguageSpec(
        name="tsx",
        extensions=(".tsx",),
        module_name="tree_sitter_typescript",
        language_fn="language_tsx",
        query_attr=None,
        query_file="typescript.scm",
    ),
    LanguageSpec(
        name="go",
        extensions=(".go",),
        module_name="tree_sitter_go",
    ),
    LanguageSpec(
        name="rust",
        extensions=(".rs",),
        module_name="tree_sitter_rust",
    ),
    LanguageSpec(
        name="java",
        extensions=(".java",),
        module_name="tree_sitter_java",
    ),
    LanguageSpec(
        name="c",
        extensions=(".c", ".h"),
        module_name="tree_sitter_c",
    ),
    LanguageSpec(
        name="cpp",
        extensions=(".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"),
        module_name="tree_sitter_cpp",
    ),
    LanguageSpec(
        name="csharp",
        extensions=(".cs",),
        module_name="tree_sitter_c_sharp",
        query_attr=None,
        query_file="csharp.scm",
    ),
    LanguageSpec(
        name="ruby",
        extensions=(".rb",),
        module_name="tree_sitter_ruby",
    ),
    LanguageSpec(
        name="php",
        extensions=(".php",),
        module_name="tree_sitter_php",
        language_fn="language_php",
    ),
    LanguageSpec(
        name="kotlin",
        extensions=(".kt", ".kts"),
        module_name="tree_sitter_kotlin",
        query_attr=None,
        query_file="kotlin.scm",
    ),
    LanguageSpec(
        name="swift",
        extensions=(".swift",),
        module_name="tree_sitter_swift",
        query_attr=None,
        query_file="swift.scm",
    ),
    LanguageSpec(
        name="scala",
        extensions=(".scala",),
        module_name="tree_sitter_scala",
        query_attr=None,
        query_file="scala.scm",
    ),
    LanguageSpec(
        name="lua",
        extensions=(".lua",),
        module_name="tree_sitter_lua",
    ),
    LanguageSpec(
        name="bash",
        extensions=(".sh", ".bash"),
        module_name="tree_sitter_bash",
        query_attr=None,
        query_file="bash.scm",
    ),
    LanguageSpec(
        name="sql",
        extensions=(".sql",),
        module_name="tree_sitter_sql",
        query_attr=None,
        query_file="sql.scm",
    ),
    LanguageSpec(
        name="yaml",
        extensions=(".yaml", ".yml"),
        module_name="tree_sitter_yaml",
        query_attr=None,
        query_file="yaml.scm",
    ),
    LanguageSpec(
        name="json",
        extensions=(".json",),
        module_name="tree_sitter_json",
        query_attr=None,
        query_file="json.scm",
    ),
    LanguageSpec(
        name="toml",
        extensions=(".toml",),
        module_name="tree_sitter_toml",
        query_attr=None,
        query_file="toml.scm",
    ),
    LanguageSpec(
        name="markdown",
        extensions=(".md", ".markdown"),
        module_name="tree_sitter_markdown",
        query_attr=None,
        query_file="markdown.scm",
    ),
)


EXTENSION_TO_SPEC = {
    extension: spec
    for spec in SUPPORTED_LANGUAGE_SPECS
    for extension in spec.extensions
}


def get_language_spec(extension: str):
    """Get the language spec for a file extension."""
    return EXTENSION_TO_SPEC.get(extension.lower())
