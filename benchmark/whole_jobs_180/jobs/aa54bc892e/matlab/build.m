function modelName = build()
% BUILD  Turntable trim regulator (discrete, fixed step T = 1/32 s).
%   Returns the name of the loaded Simulink model.
%
%   Arithmetic is carried out on stored words (integer-valued doubles, all
%   exact):  e_w = Demand_w - Tacho_w (1/32 rev/s units),
%   dv_w = clamp((3*e_w - 2*ep_w)/8, -32, 20)   (1/32 V units, limits -1..0.625 V),
%   total = vp_w + dv_w,  clamped to [-128,128], rounded to nearest word with
%   ties to even.  Note 2*ep_w/8 = ep_w/4 and 3*e_w/8 = 3/8 e in words.

modelName = 'turntable_trim';
T = 1/32;

if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);
set_param(modelName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(T), 'StopTime', '10', 'SaveFormat', 'Dataset', ...
    'SaveOutput', 'on', 'ReturnWorkspaceOutputs', 'off');
set_param(modelName, 'ExternalInput', '');

% ---- root inports ----
inD = [modelName '/Demand'];
inT = [modelName '/Tacho'];
add_block('simulink/Sources/In1', inD, 'Position', [30 40 60 54]);
add_block('simulink/Sources/In1', inT, 'Position', [30 110 60 124]);
set_param(inD, 'OutDataTypeStr', 'fixdt(0,10,5)', 'PortDimensions', '1', 'SampleTime', num2str(T));
set_param(inT, 'OutDataTypeStr', 'fixdt(0,10,5)', 'PortDimensions', '1', 'SampleTime', num2str(T));

% ---- state (unit delays, zero initial conditions, period T) ----
uEp = [modelName '/Prev_error'];
uVp = [modelName '/Prev_voltage'];
add_block('simulink/Discrete/Unit Delay', uEp, 'Position', [260 230 300 260]);
add_block('simulink/Discrete/Unit Delay', uVp, 'Position', [260 300 300 330]);
set_param(uEp, 'InitialCondition', '0', 'SampleTime', num2str(T));
set_param(uVp, 'InitialCondition', '0', 'SampleTime', num2str(T));

% ---- regulator (MATLAB Function block, combinational + state outputs) ----
fcnBlk = [modelName '/Regulator'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, 'Position', [130 50 230 380]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
chart.Script = regulatorScript();

% ---- conversion and root outport ----
dtc = [modelName '/To_Drive_type'];
add_block('simulink/Signal Attributes/Data Type Conversion', dtc, 'Position', [420 80 470 110]);
set_param(dtc, 'OutDataTypeStr', 'fixdt(1,10,5)');
outD = [modelName '/Drive'];
add_block('simulink/Sinks/Out1', outD, 'Position', [530 84 560 98]);
set_param(outD, 'OutDataTypeStr', 'fixdt(1,10,5)', 'SampleTime', num2str(T));

% ---- wiring ----
hD = add_line(modelName, 'Demand/1', 'Regulator/1');
set_param(hD, 'Name', 'Demand');
hT = add_line(modelName, 'Tacho/1', 'Regulator/2');
set_param(hT, 'Name', 'Tacho');
add_line(modelName, 'Prev_error/1', 'Regulator/3');
add_line(modelName, 'Prev_voltage/1', 'Regulator/4');
add_line(modelName, 'Regulator/2', 'Prev_error/1');
add_line(modelName, 'Regulator/3', 'Prev_voltage/1');
add_line(modelName, 'Regulator/1', 'To_Drive_type/1');
hDrive = add_line(modelName, 'To_Drive_type/1', 'Drive/1');
set_param(hDrive, 'Name', 'Drive');

Simulink.BlockDiagram.arrangeSystem(modelName);
end

function s = regulatorScript()
s = sprintf([ ...
'function [drive, epNew, vpNew] = regulator(demand, tacho, epPrev, vpPrev)\n' ...
'%% Stored words: 1 word = 1/32 rev/s (error) or 1/32 V (voltage).\n' ...
'eW = round(double(demand)*32) - round(double(tacho)*32);\n' ...
'epW = round(double(epPrev));\n' ...
'vpW = round(double(vpPrev));\n' ...
'num = 3*eW - 2*epW;\n' ...          % 8 * (voltage increment in words)
'num = min(max(num, -256), 160);\n' ... % increment limits -1 .. 0.625 V
'N = 8*vpW + num;\n' ...               % 8 * (unrounded total in words)
'n = floor(N/8);\n' ...
'r = N - 8*n;\n' ...
'if r > 4 || (r == 4 && mod(n, 2) == 1)\n' ...
'    n = n + 1;\n' ...
'end\n' ...
'w = min(max(n, -128), 128);\n' ...   % clamp total to -4 .. 4 V
'drive = w/32;\n' ...
'epNew = eW;\n' ...
'vpNew = w;\n' ...
'end\n']);
end
