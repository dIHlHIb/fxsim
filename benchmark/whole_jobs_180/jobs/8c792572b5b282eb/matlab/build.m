function mdl = build()
%BUILD Bridge deck flex recorder: discrete model, returns loaded model name.
mdl = 'deck_flex_recorder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StopTime', '1');

% ---- root inport: height ----
inH = [mdl '/height'];
add_block('simulink/Sources/In1', inH, 'Position', [30 60 60 74]);
set_param(inH, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,12,5)', ...
    'PortDimensions', '[3]', 'SampleTime', '0.0625');

% ---- core: MATLAB Function block (exact dyadic math) ----
core = [mdl '/FlexCore'];
add_block('simulink/User-Defined Functions/MATLAB Function', core, ...
    'Position', [130 40 260 110]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', core);
ch.Script = strjoin(coreScript(), newline);

% ---- explicit output conversions ----
cFlex = [mdl '/ToFlex'];
add_block('simulink/Signal Attributes/Data Type Conversion', cFlex, ...
    'Position', [310 40 360 70]);
set_param(cFlex, 'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');
cHeave = [mdl '/ToHeave'];
add_block('simulink/Signal Attributes/Data Type Conversion', cHeave, ...
    'Position', [310 90 360 120]);
set_param(cHeave, 'OutDataTypeStr', 'fixdt(1,15,9)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');

% ---- width indicators (constants) ----
cW1 = [mdl '/flexBitsConst'];
add_block('simulink/Sources/Constant', cW1, 'Position', [310 160 360 190]);
set_param(cW1, 'Value', '10', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SampleTime', '0.0625');
cW2 = [mdl '/heaveBitsConst'];
add_block('simulink/Sources/Constant', cW2, 'Position', [310 210 360 240]);
set_param(cW2, 'Value', '7', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SampleTime', '0.0625');

% ---- root outports ----
outs = {'flex', 1, 'fixdt(1,16,9)'; 'heave', 2, 'fixdt(1,15,9)'; ...
        'flexBits', 3, 'fixdt(0,6,0)'; 'heaveBits', 4, 'fixdt(0,6,0)'};
for i = 1:size(outs, 1)
    p = [mdl '/' outs{i,1}];
    add_block('simulink/Sinks/Out1', p, 'Position', [480 40+60*i 510 54+60*i]);
    set_param(p, 'Port', num2str(outs{i,2}));
end

% ---- wiring ----
add_line(mdl, 'height/1', 'FlexCore/1', 'autorouting', 'on');
add_line(mdl, 'FlexCore/1', 'ToFlex/1', 'autorouting', 'on');
add_line(mdl, 'FlexCore/2', 'ToHeave/1', 'autorouting', 'on');
add_line(mdl, 'ToFlex/1', 'flex/1', 'autorouting', 'on');
add_line(mdl, 'ToHeave/1', 'heave/1', 'autorouting', 'on');
add_line(mdl, 'flexBitsConst/1', 'flexBits/1', 'autorouting', 'on');
add_line(mdl, 'heaveBitsConst/1', 'heaveBits/1', 'autorouting', 'on');

set_param(mdl, 'SimulationCommand', 'update');
end

function lines = coreScript()
lines = {
'function [flex, heave] = FlexCore(height)'
'% Per lane: H = (x + 2*x[k-1] + x[k-2])/4 in mm; heave = (Hl+2Hc+Hr)/4;'
'% flex = H - heave.  Inport values are real mm (word * 2^-5), so all values are exact dyadic.'
'persistent xPrev1 xPrev2'
'if isempty(xPrev1)'
'    xPrev1 = zeros(3,1);'
'    xPrev2 = zeros(3,1);'
'end'
'x = double(height(:));'
'H = (x + 2*xPrev1 + xPrev2) / 4;'
'heaveIdeal = (H(1) + 2*H(2) + H(3)) / 4;'
'flexIdeal = H - heaveIdeal;'
'flex = round(flexIdeal * 16) / 16;'
'heave = round(heaveIdeal * 4) / 4;'
'xPrev2 = xPrev1;'
'xPrev1 = x;'
'end'};
end
