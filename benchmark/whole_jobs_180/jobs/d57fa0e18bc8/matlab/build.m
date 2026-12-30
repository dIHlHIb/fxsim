function mdl = build()
%BUILD Suspension load transmitter (discrete, 0.25 s, no state, no delay).
%   loadCell = sat_[-2,2.75]( 0.25 + 0.3125*(pickup - tare) ) rounded to
%   fixdt(1,10,7) (step 1/128 kN, max error 1/256 kN).

mdl = 'suspension_load_tx';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'SaveOutput', 'on', 'OutputSaveName', 'yout', 'SaveFormat', 'Dataset');

% Root inports (order: pickup = In 1, tare = In 2)
add_block('simulink/Sources/In1', [mdl '/pickup'], 'Position', [30 40 60 54]);
set_param([mdl '/pickup'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,16,8)', ...
    'SampleTime', '0.25');
add_block('simulink/Sources/In1', [mdl '/tare'], 'Position', [30 140 60 154]);
set_param([mdl '/tare'], 'Port', '2', 'OutDataTypeStr', 'fixdt(1,16,8)', ...
    'SampleTime', '0.25');

% Exact conversion of inputs to double
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/pickup_dbl'], ...
    'Position', [100 40 140 54]);
set_param([mdl '/pickup_dbl'], 'OutDataTypeStr', 'double');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/tare_dbl'], ...
    'Position', [100 140 140 154]);
set_param([mdl '/tare_dbl'], 'OutDataTypeStr', 'double');

% d = pickup - tare (mV)
add_block('simulink/Math Operations/Sum', [mdl '/diff'], 'Position', [190 80 220 110]);
set_param([mdl '/diff'], 'Inputs', '+-', 'OutDataTypeStr', 'double');

% 0.3125*d + 0.25 (kN)
add_block('simulink/Math Operations/Gain', [mdl '/k_gain'], 'Position', [260 85 300 105]);
set_param([mdl '/k_gain'], 'Gain', '0.3125', 'OutDataTypeStr', 'double');
add_block('simulink/Math Operations/Bias', [mdl '/offset'], 'Position', [330 85 370 105]);
set_param([mdl '/offset'], 'Bias', '0.25');

% Limit to [-2, 2.75] kN
add_block('simulink/Discontinuities/Saturation', [mdl '/limit'], 'Position', [400 80 440 110]);
set_param([mdl '/limit'], 'UpperLimit', '2.75', 'LowerLimit', '-2', ...
    'OutDataTypeStr', 'double');

% Round to fixdt(1,10,7) grid (nearest), saturating
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/to_load'], ...
    'Position', [470 80 510 110]);
set_param([mdl '/to_load'], 'OutDataTypeStr', 'fixdt(1,10,7)', 'RndMeth', 'Nearest', ...
    'DoSatur', 'on');

% Root outport
add_block('simulink/Sinks/Out1', [mdl '/loadCell'], 'Position', [560 85 590 105]);
set_param([mdl '/loadCell'], 'Port', '1', 'OutDataTypeStr', 'fixdt(1,10,7)', ...
    'SampleTime', '0.25');

% Wiring
add_line(mdl, 'pickup/1', 'pickup_dbl/1');
add_line(mdl, 'tare/1', 'tare_dbl/1');
add_line(mdl, 'pickup_dbl/1', 'diff/1');
add_line(mdl, 'tare_dbl/1', 'diff/2');
add_line(mdl, 'diff/1', 'k_gain/1');
add_line(mdl, 'k_gain/1', 'offset/1');
add_line(mdl, 'offset/1', 'limit/1');
add_line(mdl, 'limit/1', 'to_load/1');
add_line(mdl, 'to_load/1', 'loadCell/1');

end
