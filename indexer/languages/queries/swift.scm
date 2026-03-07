(class_declaration
  name: (type_identifier) @name) @definition.class

(protocol_declaration
  name: (type_identifier) @name) @definition.interface

(struct_declaration
  name: (type_identifier) @name) @definition.struct

(enum_declaration
  name: (type_identifier) @name) @definition.enum

(function_declaration
  name: (simple_identifier) @name) @definition.function

(call_expression
  function: (simple_identifier) @name) @reference.call

