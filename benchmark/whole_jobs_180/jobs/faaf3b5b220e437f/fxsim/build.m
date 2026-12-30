function name = build()
% Deflection driver telemetry: code (ADC counts, 0..511) -> current, loss, ampBits, wattBits.
% D = code - 197.  current = 5*D/64 A, rounded once to the 1/8 A grid (fixdt(1,9,3)).
% loss = D^2/2048 W, rounded once to the 1/8 W grid (fixdt(0,9,3)).  Both are exact
% integer arithmetic followed by one Nearest rounding, so the errors are at most
% 16 root LSBs (current limit 19, loss limit 32).  Frame cost: 9 + 9 = 18 bits.
% Discrete, one rate, period 1/64 s; no state: each output depends only on the code of its own tick.
name = 'deflection_driver';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.015625');

% root Inport
add_block('simulink/Sources/In1', [name '/code'], ...
    'OutDataTypeStr', 'fixdt(0,10,0)', 'PortDimensions', '1', 'SampleTime', '0.015625');

% D = code - 197
add_block('simulink/Sources/Constant', [name '/bias'], ...
    'Value', '-197', 'OutDataTypeStr', 'fixdt(1,11,0)');
add_block('simulink/Math Operations/Sum', [name '/D'], ...
    'Inputs', '++', 'AccumDataTypeStr', 'fixdt(1,12,0)', 'OutDataTypeStr', 'fixdt(1,11,0)', ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');

% current: 5D/64 exact, then one rounding to the 1/8 grid, then exact widening to fixdt(1,15,8)
add_block('simulink/Math Operations/Gain', [name '/kc'], ...
    'Gain', '0.078125', 'ParamDataTypeStr', 'fixdt(1,8,6)', 'OutDataTypeStr', 'fixdt(1,16,6)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/cq'], ...
    'OutDataTypeStr', 'fixdt(1,9,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/cur'], ...
    'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% loss: D*D exact, times 2^-11 exact, one rounding to the 1/8 grid, then exact widening
add_block('simulink/Math Operations/Product', [name '/sq'], ...
    'Inputs', '2', 'OutDataTypeStr', 'fixdt(1,18,0)', 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Math Operations/Gain', [name '/kl'], ...
    'Gain', '0.00048828125', 'ParamDataTypeStr', 'fixdt(1,16,15)', 'OutDataTypeStr', 'fixdt(0,18,11)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/lq'], ...
    'OutDataTypeStr', 'fixdt(0,9,3)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/los'], ...
    'OutDataTypeStr', 'fixdt(0,15,8)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on');

% width indicators: 9 bits for current (1,9,3 -> 9 total bits) and 9 bits for loss (0,9,3)
add_block('simulink/Sources/Constant', [name '/ampc'], ...
    'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,0)');
add_block('simulink/Sources/Constant', [name '/wattc'], ...
    'Value', '9', 'OutDataTypeStr', 'fixdt(0,6,0)');

% root Outports, in port order 1..4
add_block('simulink/Sinks/Out1', [name '/current']);
add_block('simulink/Sinks/Out1', [name '/loss']);
add_block('simulink/Sinks/Out1', [name '/ampBits']);
add_block('simulink/Sinks/Out1', [name '/wattBits']);

% wiring
add_line(name, 'code/1', 'D/1', 'autorouting', 'on');
add_line(name, 'bias/1', 'D/2', 'autorouting', 'on');
add_line(name, 'D/1', 'kc/1', 'autorouting', 'on');
add_line(name, 'kc/1', 'cq/1', 'autorouting', 'on');
add_line(name, 'cq/1', 'cur/1', 'autorouting', 'on');
add_line(name, 'cur/1', 'current/1', 'autorouting', 'on');
add_line(name, 'D/1', 'sq/1', 'autorouting', 'on');
add_line(name, 'D/1', 'sq/2', 'autorouting', 'on');
add_line(name, 'sq/1', 'kl/1', 'autorouting', 'on');
add_line(name, 'kl/1', 'lq/1', 'autorouting', 'on');
add_line(name, 'lq/1', 'los/1', 'autorouting', 'on');
add_line(name, 'los/1', 'loss/1', 'autorouting', 'on');
add_line(name, 'ampc/1', 'ampBits/1', 'autorouting', 'on');
add_line(name, 'wattc/1', 'wattBits/1', 'autorouting', 'on');
end
