function mdl = build()
% BUILD  Blending-station cup converter. Returns the name of the loaded model.
%   Widths chosen: cupBits = 9 (grams, 3 words), tempBits = 10 (temp, 1 word).
%   Payload = 3*9 + 10 = 37 bits per tick (<= 38).
%   Grams raw = round(g * 2^(9-5))   = round(g*16), saturated to [0, 511]
%   Temp  raw = round(T * 2^(10-6))  = round(T*16),  saturated to [-512, 511]
%   Both use exact halves toward +Inf (floor(x + 0.5)).

mdl = 'blend_convert';
CW = 9;
TW = 10;
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverMode', 'SingleTasking');
set_param(mdl, 'Solver', 'FixedStepDiscrete');
set_param(mdl, 'FixedStep', '0.0625');

% ---- root inports ----
add_block('simulink/Sources/In1', [mdl '/gross'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(0,13,7)', 'PortDimensions', '[3]', 'SampleTime', '0.0625');
add_block('simulink/Sources/In1', [mdl '/tare'], 'Port', '2', ...
    'OutDataTypeStr', 'fixdt(0,12,7)', 'PortDimensions', '1', 'SampleTime', '0.0625');
add_block('simulink/Sources/In1', [mdl '/thermal'], 'Port', '3', ...
    'OutDataTypeStr', 'fixdt(0,10,0)', 'PortDimensions', '1', 'SampleTime', '0.0625');

% ---- conversion core (MATLAB Function block, stateless) ----
core = [mdl '/convert'];
add_block('simulink/User-Defined Functions/MATLAB Function', core);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', core);
ch.Script = [ ...
'function [grams, temp] = convert(gross, tare, thermal)' newline ...
'% cup grams: net = max(gross - tare, 0) per cup; grams = net * [1/2 3/4 1]' newline ...
'% quantised to raw = round(grams * 16) (exact halves up), saturated 0..511' newline ...
'g = double(gross);' newline ...
't = double(tare);' newline ...
'sc = [8; 12; 16];' newline ...
'grams = zeros(3, 1);' newline ...
'for k = 1:3' newline ...
'    d = max(g(k) - t, 0);' newline ...
'    q = floor(d * sc(k) + 0.5);' newline ...
'    grams(k) = min(max(q, 0), 511);' newline ...
'end' newline ...
'% temperature: T = (thermal - 512)/32, raw = round(T * 16), saturated -512..511' newline ...
'x = double(thermal) - 512;' newline ...
'q = floor(x * 0.5 + 0.5);' newline ...
'temp = min(max(q, -512), 511);' newline ...
'end' newline];

ports = {'gross', 1, 'Input',  'fixdt(0,13,7)', '3';
         'tare',  2, 'Input',  'fixdt(0,12,7)', '1';
         'thermal', 3, 'Input', 'fixdt(0,10,0)', '1';
         'grams', 1, 'Output', 'double', '3';
         'temp',  2, 'Output', 'double', '1'};
% parsing the script creates the data objects; set their attributes
for p = 1:size(ports, 1)
    d = ch.find('-isa', 'Stateflow.Data', 'Name', ports{p, 1});
    d.Scope = ports{p, 3};
    d.Port = ports{p, 2};
    d.DataType = ports{p, 4};
    d.Props.Array.Size = ports{p, 5};
end

% ---- constant allocation outputs ----
add_block('simulink/Sources/Constant', [mdl '/cupBitsConst'], ...
    'Value', num2str(CW), 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.0625');
add_block('simulink/Sources/Constant', [mdl '/tempBitsConst'], ...
    'Value', num2str(TW), 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.0625');

% ---- root outports ----
add_block('simulink/Sinks/Out1', [mdl '/grams'], 'Port', '1', ...
    'OutDataTypeStr', 'fixdt(0,15,0)');
add_block('simulink/Sinks/Out1', [mdl '/temp'], 'Port', '2', ...
    'OutDataTypeStr', 'fixdt(1,15,0)');
add_block('simulink/Sinks/Out1', [mdl '/cupBits'], 'Port', '3', ...
    'OutDataTypeStr', 'fixdt(0,5,0)');
add_block('simulink/Sinks/Out1', [mdl '/tempBits'], 'Port', '4', ...
    'OutDataTypeStr', 'fixdt(0,5,0)');

% ---- wiring ----
add_line(mdl, 'gross/1', 'convert/1');
add_line(mdl, 'tare/1', 'convert/2');
add_line(mdl, 'thermal/1', 'convert/3');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/gramsCast'], ...
    'OutDataTypeStr', 'fixdt(0,15,0)');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/tempCast'], ...
    'OutDataTypeStr', 'fixdt(1,15,0)');
add_line(mdl, 'convert/1', 'gramsCast/1');
add_line(mdl, 'convert/2', 'tempCast/1');
add_line(mdl, 'gramsCast/1', 'grams/1');
add_line(mdl, 'tempCast/1', 'temp/1');
add_line(mdl, 'cupBitsConst/1', 'cupBits/1');
add_line(mdl, 'tempBitsConst/1', 'tempBits/1');
end
