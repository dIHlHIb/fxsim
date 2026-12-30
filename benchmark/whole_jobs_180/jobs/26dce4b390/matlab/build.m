function mdl = build()
% Embosser cartridge calibration: stateless combinational map from load cell
% mass (fixdt(0,7,2), g) to pulse (fixdt(0,8,4), ms) and cartridge (fixdt(0,5,1)).
% Rows apply at their lower limit (inclusive) up to the next limit (exclusive).
mdl = 'embosser_calib';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10');

fnPath = [mdl '/Calibration'];
inPath = [mdl '/loadCell'];
pPath  = [mdl '/pulse'];
cPath  = [mdl '/cartridge'];

add_block('simulink/Sources/In1', inPath, 'Position', [30 60 60 74]);
set_param(inPath, 'OutDataTypeStr', 'fixdt(0,7,2)', 'SampleTime', '0.25', 'PortDimensions', '1');

add_block('simulink/User-Defined Functions/MATLAB Function', fnPath, ...
    'Position', [120 45 240 105]);

add_block('simulink/Sinks/Out1', pPath, 'Position', [300 55 330 71]);
set_param(pPath, 'OutDataTypeStr', 'fixdt(0,8,4)', 'SampleTime', '0.25', 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', cPath, 'Position', [300 85 330 101]);
set_param(cPath, 'OutDataTypeStr', 'fixdt(0,5,1)', 'SampleTime', '0.25', 'PortDimensions', '1');

% Port names/order of root ports come from the block names above.
set_param(pPath, 'Port', '1');
set_param(cPath, 'Port', '2');

% Script of the MATLAB Function block
rt = sfroot;
m = rt.find('-isa', 'Stateflow.Machine', 'Name', mdl);
ch = m.find('-isa', 'Stateflow.EMChart', 'Path', fnPath);
ch.Script = [ ...
'function [pulse, cartridge] = calibrate(loadCell)' newline ...
'% Stateless lookup; thresholds are exact in fixdt(0,7,2).' newline ...
'if loadCell < 2' newline ...
'    pulse = 0; cartridge = 0;' newline ...
'elseif loadCell < 4.75' newline ...
'    pulse = 1.25; cartridge = 1;' newline ...
'elseif loadCell < 7.75' newline ...
'    pulse = 2.75; cartridge = 1;' newline ...
'elseif loadCell < 11.75' newline ...
'    pulse = 2.4375; cartridge = 2;' newline ...
'elseif loadCell < 17.5' newline ...
'    pulse = 3.9375; cartridge = 2;' newline ...
'elseif loadCell < 24.5' newline ...
'    pulse = 4.4375; cartridge = 3;' newline ...
'else' newline ...
'    pulse = 3.25; cartridge = 4;' newline ...
'end' newline ...
'end' newline];

in_d  = ch.find('-isa', 'Stateflow.Data', 'Name', 'loadCell');
out_p = ch.find('-isa', 'Stateflow.Data', 'Name', 'pulse');
out_c = ch.find('-isa', 'Stateflow.Data', 'Name', 'cartridge');
in_d.Scope  = 'Input';  in_d.DataType  = 'fixdt(0,7,2)'; in_d.Props.Array.Size = '1';
out_p.Scope = 'Output'; out_p.DataType = 'double'; out_p.Props.Array.Size = '1';
out_c.Scope = 'Output'; out_c.DataType = 'double'; out_c.Props.Array.Size = '1';

pDTC = [mdl '/pulseConv'];
cDTC = [mdl '/cartridgeConv'];
add_block('simulink/Signal Attributes/Data Type Conversion', pDTC, 'Position', [260 50 290 70]);
set_param(pDTC, 'OutDataTypeStr', 'fixdt(0,8,4)');
add_block('simulink/Signal Attributes/Data Type Conversion', cDTC, 'Position', [260 90 290 110]);
set_param(cDTC, 'OutDataTypeStr', 'fixdt(0,5,1)');
add_line(mdl, 'loadCell/1', 'Calibration/1', 'autorouting', 'on');
add_line(mdl, 'Calibration/1', 'pulseConv/1', 'autorouting', 'on');
add_line(mdl, 'pulseConv/1', 'pulse/1', 'autorouting', 'on');
add_line(mdl, 'Calibration/2', 'cartridgeConv/1', 'autorouting', 'on');
add_line(mdl, 'cartridgeConv/1', 'cartridge/1', 'autorouting', 'on');
end
