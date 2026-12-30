function name = build()
% Registration-stage correction selector, built from Simulink core blocks only.
% All arithmetic is exact: stored words are converted to double (word*2^-5),
% sums of two 12-bit values and their absolute values are exact in double.
name = 'registration_select';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125');

T = 'fixdt(1,12,5)';
L = 'simulink/';
P = @(b) [name '/' b];

% Root inports (order: offset, coarse, fine)
add_block([L 'Sources/In1'], P('offset'), 'Port', '1', 'OutDataTypeStr', T, 'SampleTime', '0.125');
add_block([L 'Sources/In1'], P('coarse'), 'Port', '2', 'OutDataTypeStr', T, 'SampleTime', '0.125');
add_block([L 'Sources/In1'], P('fine'),   'Port', '3', 'OutDataTypeStr', T, 'SampleTime', '0.125');

% Exact conversion to double
add_block([L 'Signal Attributes/Data Type Conversion'], P('dO'), 'OutDataTypeStr', 'double');
add_block([L 'Signal Attributes/Data Type Conversion'], P('dC'), 'OutDataTypeStr', 'double');
add_block([L 'Signal Attributes/Data Type Conversion'], P('dF'), 'OutDataTypeStr', 'double');

% Hypothetical residuals rc = offset+coarse, rf = offset+fine
add_block([L 'Math Operations/Sum'], P('rc'), 'Inputs', '++');
add_block([L 'Math Operations/Sum'], P('rf'), 'Inputs', '++');
add_block([L 'Math Operations/Abs'], P('ao'));
add_block([L 'Math Operations/Abs'], P('mc'));
add_block([L 'Math Operations/Abs'], P('mf'));

% Improvement tests (strict) and preference (fine strictly smaller)
add_block([L 'Logic and Bit Operations/Relational Operator'], P('okc'), 'Operator', '<');
add_block([L 'Logic and Bit Operations/Relational Operator'], P('okf'), 'Operator', '<');
add_block([L 'Logic and Bit Operations/Relational Operator'], P('fLess'), 'Operator', '<');
add_block([L 'Logic and Bit Operations/Logical Operator'], P('notOkc'), 'Operator', 'NOT', 'Inputs', '1');
add_block([L 'Logic and Bit Operations/Logical Operator'], P('orPref'), 'Operator', 'OR', 'Inputs', '2');
add_block([L 'Logic and Bit Operations/Logical Operator'], P('selF'), 'Operator', 'AND', 'Inputs', '2');
add_block([L 'Logic and Bit Operations/Logical Operator'], P('notSelF'), 'Operator', 'NOT', 'Inputs', '1');
add_block([L 'Logic and Bit Operations/Logical Operator'], P('selC'), 'Operator', 'AND', 'Inputs', '2');

% Selection
add_block([L 'Sources/Constant'], P('zero'), 'Value', '0', 'OutDataTypeStr', 'double');
add_block([L 'Signal Routing/Switch'], P('swC'), 'Criteria', 'u2 ~= 0');
add_block([L 'Signal Routing/Switch'], P('swF'), 'Criteria', 'u2 ~= 0');

% Output conversion and root outport
add_block([L 'Signal Attributes/Data Type Conversion'], P('toOut'), 'OutDataTypeStr', T);
add_block([L 'Sinks/Out1'], P('move'), 'Port', '1', 'OutDataTypeStr', T);

% Wiring
add_line(name, 'offset/1', 'dO/1');
add_line(name, 'coarse/1', 'dC/1');
add_line(name, 'fine/1', 'dF/1');

add_line(name, 'dO/1', 'rc/1');
add_line(name, 'dC/1', 'rc/2');
add_line(name, 'dO/1', 'rf/1');
add_line(name, 'dF/1', 'rf/2');

add_line(name, 'dO/1', 'ao/1');
add_line(name, 'rc/1', 'mc/1');
add_line(name, 'rf/1', 'mf/1');

add_line(name, 'mc/1', 'okc/1');
add_line(name, 'ao/1', 'okc/2');
add_line(name, 'mf/1', 'okf/1');
add_line(name, 'ao/1', 'okf/2');
add_line(name, 'mf/1', 'fLess/1');
add_line(name, 'mc/1', 'fLess/2');

add_line(name, 'okc/1', 'notOkc/1');
add_line(name, 'notOkc/1', 'orPref/1');
add_line(name, 'fLess/1', 'orPref/2');
add_line(name, 'okf/1', 'selF/1');
add_line(name, 'orPref/1', 'selF/2');
add_line(name, 'selF/1', 'notSelF/1');
add_line(name, 'okc/1', 'selC/1');
add_line(name, 'notSelF/1', 'selC/2');

% swC: pass coarse when selC, else 0
add_line(name, 'dC/1', 'swC/1');
add_line(name, 'selC/1', 'swC/2');
add_line(name, 'zero/1', 'swC/3');
% swF: pass fine when selF, else swC result
add_line(name, 'dF/1', 'swF/1');
add_line(name, 'selF/1', 'swF/2');
add_line(name, 'swC/1', 'swF/3');

add_line(name, 'swF/1', 'toOut/1');
add_line(name, 'toOut/1', 'move/1');

end
