function name = build()
% BUILD  Creates the winding brake bias/command model in memory and returns its name.
name = 'winding_brake';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
open_system(name);
Ts = '0.03125';

ins  = {'goal', 'measured', 'mode', 'hand'};
inT  = {'fixdt(1,10,4)', 'fixdt(1,10,4)', 'fixdt(0,3,0)', 'fixdt(1,10,4)'};
outs = {'command', 'bias'};
outT = {'fixdt(1,9,4)', 'fixdt(1,9,4)'};

% root inports
for k = 1:numel(ins)
    p = [name '/' ins{k}];
    add_block('simulink/Sources/In1', p, 'Position', [30 40+70*(k-1) 60 54+70*(k-1)]);
    set_param(p, 'OutDataTypeStr', inT{k}, 'PortDimensions', '1', ...
        'SampleTime', Ts, 'SignalType', 'real');
end

% control logic (MATLAB Function block)
fb = [name '/Control'];
add_block('simulink/User-Defined Functions/MATLAB Function', fb, ...
    'Position', [200 60 380 230]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fb);
ch.Script = fileread_script();
for k = 1:numel(ins)
    d = ch.find('-isa', 'Stateflow.Data', 'Name', ins{k});
    d.Scope = 'Input';
    d.DataType = inT{k};
end
for k = 1:numel(outs)
    d = ch.find('-isa', 'Stateflow.Data', 'Name', outs{k});
    d.Scope = 'Output';
    d.DataType = outT{k};
end

% root outports
for k = 1:numel(outs)
    p = [name '/' outs{k}];
    add_block('simulink/Sinks/Out1', p, 'Position', [460 60+80*(k-1) 490 74+80*(k-1)]);
    set_param(p, 'OutDataTypeStr', outT{k}, 'PortDimensions', '1', ...
        'SampleTime', Ts);
end

% wiring
for k = 1:numel(ins)
    add_line(name, [ins{k} '/1'], sprintf('Control/%d', k));
end
for k = 1:numel(outs)
    add_line(name, sprintf('Control/%d', k), [outs{k} '/1']);
end
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '1');
end

function s = fileread_script()
L = {
'function [command, bias] = control(goal, measured, mode, hand)'
'% Stored-word arithmetic, exact in double.'
'persistent B'
'if isempty(B)'
'    B = 0;'
'end'
'gw = double(goal) * 16;'
'mw = double(measured) * 16;'
'hw = double(hand) * 16;'
'm = double(mode);'
'E = gw - mw;'
'P = floor(3 * E / 4);'
'cw = 0;'
'if m == 3'
'    B = 0;'
'    cw = 0;'
'elseif m == 0'
'    cw = 0;'
'elseif m == 2'
'    cw = min(max(hw, -96), 96);'
'    B = min(max(cw - P, -80), 80);'
'else'
'    C = min(max(B + floor((E + 4) / 8), -80), 80);'
'    reject = (E > 0 && P + C > 96) || (E < 0 && P + C < -96);'
'    if ~reject'
'        B = C;'
'    end'
'    cw = min(max(P + B, -96), 96);'
'end'
'command = fi(cw / 16, 1, 9, 4);'
'bias = fi(B / 16, 1, 9, 4);'
};
s = strjoin(L, newline);
end
