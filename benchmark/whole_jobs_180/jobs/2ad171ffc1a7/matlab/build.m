function mdl = build()
%BUILD  Flume survey height-correction model (Simulink, fixed-step 0.125 s).
%   Returns the name of the loaded model.
%
%   Chosen precision: all three charged knot ordinates use width 11
%   (a = 11, b = 11, c = 11; cost a + 2b + c = 44 <= 45).
%   Reported knots (mm), codes at width 11 (step 2^-5 mm):
%     station 0 m : surveyed 805/256  -> code 101 -> 808/256
%     station 1 m : surveyed 1482/256 -> code 185 -> 1480/256
%     station 2 m : surveyed -501/256 -> code -63 -> -504/256
%   Carrier words (fixdt(1,14,8)): code * 2^(14-11) = 808, 1480, -504.

mdl = 'flume_survey_correction';
if bdIsLoaded(mdl)
    set_param(mdl, 'Dirty', 'off');
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125');

% ---- root inport: station ---------------------------------------------
inBlk = [mdl '/station'];
add_block('simulink/Sources/In1', inBlk, 'Position', [30 60 60 74]);
set_param(inBlk, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,9,4)', ...
    'PortDimensions', '1', 'SampleTime', '0.125');

% ---- knots constant (reported ordinates, fixdt(1,14,8), 3x1) -------------
kBlk = [mdl '/knots_value'];
add_block('simulink/Sources/Constant', kBlk, 'Position', [30 150 90 180]);
set_param(kBlk, 'Value', '[808/256; 1480/256; -504/256]', ...
    'OutDataTypeStr', 'fixdt(1,14,8)', 'SampleTime', '0.125', ...
    'VectorParams1D', 'on');

% ---- widths constant (fixdt(1,8,2), 3x1, integer values 11,11,11) -------
wBlk = [mdl '/widths_value'];
add_block('simulink/Sources/Constant', wBlk, 'Position', [30 230 90 260]);
set_param(wBlk, 'Value', '[11; 11; 11]', ...
    'OutDataTypeStr', 'fixdt(1,8,2)', 'SampleTime', '0.125', ...
    'VectorParams1D', 'on');

% ---- piecewise linear interpolation of reported knots -------------------
fBlk = [mdl '/span_interp'];
add_block('simulink/User-Defined Functions/MATLAB Function', fBlk, ...
    'Position', [170 80 330 200]);
nl = char(10);
code = ['function h = span_interp(s, k)' nl ...
 '% s : station in m (exact, multiple of 1/16)' nl ...
 '% k : reported knot ordinates in mm, [k0; k1; k2]' nl ...
 'sd = double(s);' nl ...
 'kd = double(k);' nl ...
 'if sd <= 1' nl ...
 '    h = kd(1) + (kd(2) - kd(1)) * sd;' nl ...
 'else' nl ...
 '    h = kd(2) + (kd(3) - kd(2)) * (sd - 1);' nl ...
 'end' nl ...
 'end' nl];
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fBlk);
ch.Script = code;
dataObjs = ch.find('-isa', 'Stateflow.Data');
for i = 1:numel(dataObjs)
    d = dataObjs(i);
    switch d.Name
        case 's'
            d.DataType = 'fixdt(1,9,4)';
            d.Props.Array.Size = '1';
        case 'k'
            d.DataType = 'fixdt(1,14,8)';
            d.Props.Array.Size = '[3 1]';
        case 'h'
            d.DataType = 'double';
            d.Props.Array.Size = '1';
    end
end

% ---- root outports ------------------------------------------------------
hBlk = [mdl '/height'];
add_block('simulink/Sinks/Out1', hBlk, 'Position', [400 110 430 124]);
set_param(hBlk, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,18,12)', ...
    'SampleTime', '0.125');
kOut = [mdl '/knots'];
add_block('simulink/Sinks/Out1', kOut, 'Position', [170 300 200 314]);
set_param(kOut, 'Port', '2', 'OutDataTypeStr', 'fixdt(1,14,8)', ...
    'SampleTime', '0.125');
wOut = [mdl '/widths'];
add_block('simulink/Sinks/Out1', wOut, 'Position', [170 340 200 354]);
set_param(wOut, 'Port', '3', 'OutDataTypeStr', 'fixdt(1,8,2)', ...
    'SampleTime', '0.125');

% ---- wiring -------------------------------------------------------------
add_line(mdl, 'station/1', 'span_interp/1');
add_line(mdl, 'knots_value/1', 'span_interp/2');
cBlk = [mdl '/to_height_format'];
add_block('simulink/Signal Attributes/Data Type Conversion', cBlk, ...
    'Position', [360 110 400 130]);
set_param(cBlk, 'OutDataTypeStr', 'fixdt(1,18,12)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'off');
add_line(mdl, 'span_interp/1', 'to_height_format/1');
add_line(mdl, 'to_height_format/1', 'height/1');
add_line(mdl, 'knots_value/1', 'knots/1');
add_line(mdl, 'widths_value/1', 'widths/1');

end
