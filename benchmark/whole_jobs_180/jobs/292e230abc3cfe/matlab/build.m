function mdl = build()
% BUILD  Construct the field-microphone gate model in memory and return its name.
%   Ports: In Audio, Quality, Blank; Out Monitor, OpenGate (see task contract).
%   Fixed-step discrete solver at the 0.03125 s port period.

mdl = 'mic_gate';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);

Ts = '0.03125';
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StartTime', '0', 'StopTime', '100');

% ---- root inports -------------------------------------------------------
inNames = {'Audio', 'Quality', 'Blank'};
inTypes = {'fixdt(1,13,6)', 'fixdt(0,10,6)', 'fixdt(0,3,1)'};
for k = 1:3
    b = [mdl '/' inNames{k}];
    add_block('simulink/Sources/In1', b, 'Position', [30, 40 + 70*(k-1), 60, 54 + 70*(k-1)]);
    set_param(b, 'OutDataTypeStr', inTypes{k}, 'SampleTime', Ts, ...
        'PortDimensions', '[1 1]', 'Port', num2str(k));
end

% ---- gate logic (MATLAB Function block) ---------------------------------
fb = [mdl '/Gate'];
add_block('simulink/User-Defined Functions/MATLAB Function', fb, 'Position', [150, 40, 330, 200]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fb);
chart.Script = gateScript();

ins = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Input');
for k = 1:numel(ins)
    idx = find(strcmp(inNames, ins(k).Name), 1);
    ins(k).DataType = inTypes{idx};
end
outs = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Output');
for k = 1:numel(outs)
    if strcmp(outs(k).Name, 'Monitor')
        outs(k).DataType = 'fixdt(1,13,6)';
    else
        outs(k).DataType = 'fixdt(0,3,1)';
    end
end

% ---- root outports ------------------------------------------------------
outNames = {'Monitor', 'OpenGate'};
outTypes = {'fixdt(1,13,6)', 'fixdt(0,3,1)'};
for k = 1:2
    b = [mdl '/' outNames{k}];
    add_block('simulink/Sinks/Out1', b, 'Position', [420, 60 + 90*(k-1), 450, 74 + 90*(k-1)]);
    set_param(b, 'OutDataTypeStr', outTypes{k}, 'SampleTime', Ts, ...
        'PortDimensions', '[1 1]', 'Port', num2str(k));
end

% ---- wiring -------------------------------------------------------------
for k = 1:3
    add_line(mdl, [inNames{k} '/1'], ['Gate/' num2str(k)], 'autorouting', 'on');
end
for k = 1:2
    add_line(mdl, ['Gate/' num2str(k)], [outNames{k} '/1'], 'autorouting', 'on');
end

set_param(mdl, 'SimulationMode', 'normal');
end

function s = gateScript()
L = {
'function [Monitor, OpenGate] = gate_step(Audio, Quality, Blank)'
'%#codegen'
'% isOpen: gate state. streak: consecutive unblanked Quality>=5 ticks while closed (0..2 stored).'
'persistent isOpen streak'
'if isempty(isOpen)'
'    isOpen = false;'
'    streak = uint8(0);'
'end'
'if Blank == 1'
'    isOpen = false;'
'    streak = uint8(0);'
'elseif isOpen'
'    if Quality < 3.5'
'        isOpen = false;'
'        streak = uint8(0);'
'    end'
'else'
'    if Quality >= 5'
'        if streak < 2'
'            streak = streak + uint8(1);'
'        else'
'            isOpen = true;'
'            streak = uint8(0);'
'        end'
'    else'
'        streak = uint8(0);'
'    end'
'end'
'Monitor = fi(0, 1, 13, 6);'
'OpenGate = fi(0, 0, 3, 1);'
'if isOpen'
'    Monitor = Audio;'
'    OpenGate = fi(1, 0, 3, 1);'
'end'
};
s = strjoin(L, newline);
end
