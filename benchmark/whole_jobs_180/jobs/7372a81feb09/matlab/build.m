function mdl = build()
% Dosing-valve manual/automatic transfer, built in memory (no files needed).
% Stored-word arithmetic is carried out in exact doubles inside a MATLAB
% Function block; root ports carry the required fixdt types.
mdl = 'dosing_valve_transfer';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '10');

names = {'target', 'flow', 'lever', 'autoMode'};
types = {'fixdt(0,10,4)', 'fixdt(0,10,4)', 'fixdt(1,11,4)', 'fixdt(0,2,1)'};
for k = 1:4
    b = [mdl '/' names{k}];
    add_block('simulink/Sources/In1', b, 'Port', num2str(k), 'Position', [30 40+70*(k-1) 60 54+70*(k-1)]);
    set_param(b, 'OutDataTypeStr', types{k}, 'SampleTime', '0.125', ...
        'PortDimensions', '1', 'Interpolate', 'off');
    c = [mdl '/to_double_' names{k}];
    add_block('simulink/Signal Attributes/Data Type Conversion', c, ...
        'Position', [110 40+70*(k-1) 150 60+70*(k-1)]);
    set_param(c, 'OutDataTypeStr', 'double');
    add_line(mdl, [names{k} '/1'], ['to_double_' names{k} '/1']);
end

fn = [mdl '/ValveLogic'];
add_block('simulink/User-Defined Functions/MATLAB Function', fn, ...
    'Position', [230 60 370 200]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fn);
ch.Script = strjoin(valveScript(), newline);

for k = 1:4
    add_line(mdl, ['to_double_' names{k} '/1'], sprintf('ValveLogic/%d', k));
end

outs = {'valve', 'trim'};
for k = 1:2
    d = [mdl '/to_fixed_' outs{k}];
    add_block('simulink/Signal Attributes/Data Type Conversion', d, ...
        'Position', [420 60+90*(k-1) 460 80+90*(k-1)]);
    set_param(d, 'OutDataTypeStr', 'fixdt(1,11,4)');
    o = [mdl '/' outs{k}];
    add_block('simulink/Sinks/Out1', o, 'Port', num2str(k), ...
        'Position', [520 60+90*(k-1) 550 74+90*(k-1)]);
    set_param(o, 'OutDataTypeStr', 'fixdt(1,11,4)', 'PortDimensions', '1', 'SampleTime', '0.125');
    add_line(mdl, sprintf('ValveLogic/%d', k), ['to_fixed_' outs{k} '/1']);
    add_line(mdl, ['to_fixed_' outs{k} '/1'], [outs{k} '/1']);
end
end

function s = valveScript()
s = {
'function [valve_r, trim_r] = ValveLogic(target_r, flow_r, lever_r, autoMode_r)'
'% Inputs arrive as real values (stored word * 2^-F); convert to stored words.'
'% persistent trim state I, initialised to 24 words before tick zero.'
'persistent I'
'if isempty(I)'
'    I = 24;'
'end'
'target = round(target_r*16);'
'flow = round(flow_r*16);'
'lever = round(lever_r*16);'
'auto = round(autoMode_r*2);'
'e = target - flow;'
'P = floor(3*e/8);'
'D = floor(e/4);'
'if auto == 1'
'    q = P + I;'
'    valve = min(max(q, 0), 224);'
'    if (q >= 224 && e > 0) || (q <= 0 && e < 0)'
'        prov = I;'
'    else'
'        prov = I + D;'
'    end'
'else'
'    valve = min(max(lever, 0), 224);'
'    prov = valve - P;'
'end'
'trim = min(max(prov, -80), 304);'
'I = trim;'
'valve_r = valve/16;'
'trim_r = trim/16;'
'end'};
end
