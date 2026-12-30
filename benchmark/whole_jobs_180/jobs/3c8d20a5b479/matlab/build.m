function mdl = build()
% Builds the gloss-history tracker model in memory and returns its name.
% Five-entry accept history of threshold bits; outputs are the count of ones
% and the count of unequal adjacent pairs after the tick's action.
mdl = 'gloss_history_tracker';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StopTime', '10', 'SaveOutput', 'off', ...
    'SaveFormat', 'Dataset');

% Root inports
inNames = {'score', 'valid', 'startLot'};
inTypes = {'fixdt(0,9,2)', 'fixdt(0,3,0)', 'fixdt(0,3,0)'};
for k = 1:3
    p = [mdl '/' inNames{k}];
    add_block('simulink/Sources/In1', p, 'Position', [30 40+70*(k-1) 60 54+70*(k-1)]);
    set_param(p, 'OutDataTypeStr', inTypes{k}, 'SampleTime', '0.0625');
end

% Tracker logic
blk = [mdl '/Tracker'];
add_block('simulink/User-Defined Functions/MATLAB Function', blk, ...
    'Position', [160 40 300 170]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', blk);
ch.Script = [ ...
'function [hits, changes] = tracker(score, valid, startLot)' newline ...
'%#codegen' newline ...
'persistent h' newline ...
'if isempty(h)' newline ...
'    h = false(1, 5);' newline ...
'end' newline ...
'if startLot == 1' newline ...
'    h = false(1, 5);' newline ...
'elseif valid == 1' newline ...
'    b = double(score) >= 9.25;' newline ...
'    h = [h(2:5), b];' newline ...
'end' newline ...
'hits = uint8(sum(h));' newline ...
'changes = uint8(sum(h(1:4) ~= h(2:5)));' newline ...
'end' newline];

% Data types on the function interface
dts = ch.find('-isa', 'Stateflow.Data');
for k = 1:numel(dts)
    switch dts(k).Name
        case 'score'
            dts(k).DataType = 'fixdt(0,9,2)';
        case {'valid', 'startLot'}
            dts(k).DataType = 'fixdt(0,3,0)';
        case {'hits', 'changes'}
            dts(k).DataType = 'uint8';
    end
end

% Root outports, each fed through a conversion to fixdt(0,3,0)
outNames = {'hits', 'changes'};
for k = 1:2
    cv = [mdl '/to_' outNames{k}];
    add_block('simulink/Signal Attributes/Data Type Conversion', cv, ...
        'Position', [330 60+70*(k-1) 360 84+70*(k-1)]);
    set_param(cv, 'OutDataTypeStr', 'fixdt(0,3,0)');
    p = [mdl '/' outNames{k}];
    add_block('simulink/Sinks/Out1', p, 'Position', [400 60+70*(k-1) 430 74+70*(k-1)]);
    set_param(p, 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', '0.0625');
end

% Wiring: inputs to tracker, tracker outputs to outports
for k = 1:3
    add_line(mdl, sprintf('%s/1', inNames{k}), sprintf('Tracker/%d', k));
end
add_line(mdl, 'Tracker/1', 'to_hits/1');
add_line(mdl, 'Tracker/2', 'to_changes/1');
add_line(mdl, 'to_hits/1', 'hits/1');
add_line(mdl, 'to_changes/1', 'changes/1');
end
