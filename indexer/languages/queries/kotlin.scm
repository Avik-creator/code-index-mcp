(class_declaration
  name: (identifier) @name) @definition.class

(object_declaration
  name: (identifier) @name) @definition.class

(function_declaration
  name: (identifier) @name) @definition.function

(interface_declaration
  name: (type_identifier) @name) @definition.interface

(call_expression
  function: (simple_identifier) @name) @reference.call

