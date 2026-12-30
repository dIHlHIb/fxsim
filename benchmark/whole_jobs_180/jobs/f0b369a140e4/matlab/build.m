function name = build()
% Greenhouse mist valve controller.
% Builds the model in memory (no file is written) and returns its name.
% Internal arithmetic is on stored words held as integer-valued doubles;
% port scaling uses exact power-of-two gains (16 for fixdt(1,13,4), 2 for fixdt(1,7,1)).
name = 'mist_valve_ctrl';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
load_system(name);

set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.5', 'StopTime', '10');

W = 'simulink/';
pIn = [name '/'];
pos = @(x, y) [x, y, x + 60, y + 30];

% --- root inports -----------------------------------------------------
inNames = {'setRh', 'rh', 'mode', 'hand'};
inTypes = {'fixdt(1,13,4)', 'fixdt(1,13,4)', 'fixdt(1,7,1)', 'fixdt(1,13,4)'};
inScale = [16, 16, 2, 16];
for k = 1:4
    y = 30 + 70*(k-1);
    b = [pIn 'In_' inNames{k}];
    add_block([W 'Sources/In1'], b, 'Position', pos(30, y));
    set_param(b, 'Port', num2str(k), 'OutDataTypeStr', inTypes{k}, ...
        'SampleTime', '0.5');
    dc = [pIn 'ToDbl_' inNames{k}];
    add_block([W 'Signal Attributes/Data Type Conversion'], dc, 'Position', pos(120, y));
    set_param(dc, 'OutDataTypeStr', 'double');
    g = [pIn 'Word_' inNames{k}];
    add_block([W 'Math Operations/Gain'], g, 'Position', pos(210, y));
    set_param(g, 'Gain', num2str(inScale(k)));
    add_line(name, ['In_' inNames{k} '/1'], ['ToDbl_' inNames{k} '/1'], 'autorouting', 'on');
    add_line(name, ['ToDbl_' inNames{k} '/1'], ['Word_' inNames{k} '/1'], 'autorouting', 'on');
end

% --- state: previous correction word -----------------------------------
ud = [pIn 'Corr_Delay'];
add_block([W 'Discrete/Unit Delay'], ud, 'Position', pos(330, 230));
set_param(ud, 'InitialCondition', '0', 'SampleTime', '0.5');

% --- control law ----------------------------------------------------------
ctl = [pIn 'Control'];
add_block('simulink/User-Defined Functions/MATLAB Function', ctl, 'Position', pos(330, 60));
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', ctl);
ch.Script = fileread_script();

% wire inputs: setRh, rh, mode, hand, I
for k = 1:4
    add_line(name, ['Word_' inNames{k} '/1'], ['Control/' num2str(k)], 'autorouting', 'on');
end
add_line(name, 'Corr_Delay/1', 'Control/5', 'autorouting', 'on');

% --- outputs ------------------------------------------------------------
outNames = {'valve', 'correction'};
for k = 1:2
    y = 60 + 150*(k-1);
    g = [pIn 'Unscale_' outNames{k}];
    add_block([W 'Math Operations/Gain'], g, 'Position', pos(470, y));
    set_param(g, 'Gain', '1/16');
    dc = [pIn 'ToFix_' outNames{k}];
    add_block([W 'Signal Attributes/Data Type Conversion'], dc, 'Position', pos(560, y));
    set_param(dc, 'OutDataTypeStr', 'fixdt(1,13,4)');
    op = [pIn 'Out_' outNames{k}];
    add_block([W 'Sinks/Out1'], op, 'Position', pos(650, y));
    set_param(op, 'Port', num2str(k), 'OutDataTypeStr', 'fixdt(1,13,4)', 'SampleTime', '0.5');
    add_line(name, ['Control/' num2str(k)], ['Unscale_' outNames{k} '/1'], 'autorouting', 'on');
    add_line(name, ['Unscale_' outNames{k} '/1'], ['ToFix_' outNames{k} '/1'], 'autorouting', 'on');
    add_line(name, ['ToFix_' outNames{k} '/1'], ['Out_' outNames{k} '/1'], 'autorouting', 'on');
end
% correction state feedback (after output chain taps the control output)
add_line(name, 'Control/2', 'Corr_Delay/1', 'autorouting', 'on');

end

function s = fileread_script()
s = [ ...
'function [valve, correction] = control(setRh, rh, mode, hand, I)', newline, ...
'e = setRh - rh;', newline, ...
'P = floor(3*e/4);', newline, ...
'R = 320 + P + I;', newline, ...
'if mode == 0', newline, ...
'    valve = min(max(R, 0), 1280);', newline, ...
'    d = floor(e/8);', newline, ...
'    prop = I + d;', newline, ...
'    if (R > 1280 && d > 0) || (R < 0 && d < 0)', newline, ...
'        prop = I;', newline, ...
'    end', newline, ...
'elseif mode == 1', newline, ...
'    valve = hand;', newline, ...
'    prop = hand - 320 - P;', newline, ...
'else', newline, ...
'    valve = 0;', newline, ...
'    prop = floor(3*I/4);', newline, ...
'end', newline, ...
'correction = min(max(prop, -1024), 1024);', newline, ...
'end', newline];
end
