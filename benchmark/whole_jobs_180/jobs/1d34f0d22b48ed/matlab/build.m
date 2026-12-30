function mdl = build()
%BUILD  Lamp current regulator with quantized light-meter feedback.
%   Returns the name of a loaded Simulink model "LampRegulator".
%
%   Integer scaling used internally (all exact in double precision):
%     Efficacy  E = e/128   (e integer, 0..2047)
%     Goal      G = g/128   (g integer, 0..1023)
%     Drive     D = d/32    (d integer, 0..127)
%     Light     L = l/64    (l integer), l = floor((e*d + 32)/64)
%     Next drive (1/32 units, pre-clamp) n = floor((32*d + g - 2*l + 16)/32)
%     clamped to [0,127]; this is the stored state (initial d = 32).
%   Light equals round-half-up(E*D to 1/64); the next Drive equals
%   round-half-up(D + (G-L)/8 to 1/32) clamped to [0, 3.96875].

mdl = 'LampRegulator';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
load_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '10', 'SaveOutput', 'off', ...
    'SaveFormat', 'Dataset', 'ReturnWorkspaceOutputs', 'off');

% --- root inports ---------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/Efficacy'], 'Position', [30 40 60 54]);
set_param([mdl '/Efficacy'], 'OutDataTypeStr', 'fixdt(0,11,7)', ...
    'PortDimensions', '1', 'SampleTime', '0.5');
add_block('simulink/Sources/In1', [mdl '/Goal'], 'Position', [30 120 60 134]);
set_param([mdl '/Goal'], 'OutDataTypeStr', 'fixdt(0,11,7)', ...
    'PortDimensions', '1', 'SampleTime', '0.5');

% --- state: Drive, initial 1 mA -------------------------------------------
add_block('simulink/Discrete/Unit Delay', [mdl '/DriveState'], ...
    'Position', [250 200 290 230]);
set_param([mdl '/DriveState'], 'InitialCondition', '1', 'SampleTime', '0.5');

% --- regulator logic --------------------------------------------------------
add_block('simulink/User-Defined Functions/MATLAB Function', [mdl '/Regulator'], ...
    'Position', [120 60 220 180]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', [mdl '/Regulator']);
ch.Script = regulatorScript();
dd = ch.find('-isa', 'Stateflow.Data');
for k = 1:numel(dd)
    switch dd(k).Name
        case 'Light'
            dd(k).DataType = 'fixdt(0,11,6)';
        case 'DriveNext'
            dd(k).DataType = 'fixdt(0,7,5)';
    end
end

% --- root outports ----------------------------------------------------------
add_block('simulink/Sinks/Out1', [mdl '/Drive'], 'Position', [400 200 430 214]);
set_param([mdl '/Drive'], 'OutDataTypeStr', 'fixdt(0,7,5)', 'SampleTime', '0.5');
add_block('simulink/Sinks/Out1', [mdl '/Light'], 'Position', [400 60 430 74]);
set_param([mdl '/Light'], 'OutDataTypeStr', 'fixdt(0,11,6)', 'SampleTime', '0.5');

% --- wiring -----------------------------------------------------------------
add_line(mdl, 'Efficacy/1', 'Regulator/1');
add_line(mdl, 'Goal/1', 'Regulator/2');
add_line(mdl, 'DriveState/1', 'Regulator/3');
add_line(mdl, 'DriveState/1', 'Drive/1');
add_line(mdl, 'Regulator/1', 'Light/1');
add_line(mdl, 'Regulator/2', 'DriveState/1');

end

function s = regulatorScript()
s = sprintf([ ...
'function [Light, DriveNext] = regulate(Efficacy, Goal, Drive)\n' ...
'%% Exact integer arithmetic (all values are dyadic and small).\n' ...
'e = round(double(Efficacy) * 128);\n' ...
'g = round(double(Goal) * 128);\n' ...
'd = round(double(Drive) * 32);\n' ...
'l = floor((e * d + 32) / 64);\n' ...
'n = floor((32 * d + g - 2 * l + 16) / 32);\n' ...
'n = min(max(n, 0), 127);\n' ...
'Light = fi(l / 64, 0, 11, 6);\n' ...
'DriveNext = fi(n / 32, 0, 7, 5);\n' ...
'end\n']);
end
