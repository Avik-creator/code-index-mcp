(class_definition
  name: (identifier) @name) @definition.class

(object_definition
  name: (identifier) @name) @definition.module

(trait_definition
  name: (identifier) @name) @definition.interface

(function_definition
  name: (identifier) @name) @definition.function

(call_expression
  function: (identifier) @name) @reference.call

