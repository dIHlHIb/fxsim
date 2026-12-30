function mdl = build()
% Grout nozzle compensation: combinational piecewise-linear calibration of
% head (fixdt(1,13,6)) into lead and trim, each rounded to the nearest code
% (ties toward +inf) of its field, decoded exactly onto fixdt(1,18,10).
% Payload: leadBits = 8 (I=4, step 2^-4), trimBits = 7 (I=3, step 2^-4),
% with trim carried to two receiver copies: 8 + 2*7 = 22 <= 24 bits.
mdl = 'grout_nozzle_comp';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.25', ...
    'StartTime', '0', 'StopTime', '0.25', 'SolverMode', 'SingleTasking');

T = 0.25;
% ---- root inport --------------------------------------------------------
addBlk('simulink/Sources/In1', [mdl '/head'], [30 60 60 74]);
set_param([mdl '/head'], 'OutDataTypeStr', 'fixdt(1,13,6)', ...
    'SampleTime', num2str(T), 'Port', '1');
addBlk('simulink/Signal Attributes/Data Type Conversion', [mdl '/headToDouble'], [110 55 150 75]);
set_param([mdl '/headToDouble'], 'OutDataTypeStr', 'double');
add_line(mdl, 'head/1', 'headToDouble/1', 'autorouting', 'on');

% ---- calibration (piecewise linear, clipped above last knot) -----------
bp = '[0 2 6 7 11]';
addLut([mdl '/leadCal'], bp, '[1 2.5 1.5 3 5]', [220 40 320 80]);
addLut([mdl '/trimCal'], bp, '[-2 -1.5 0 -0.25 -2.25]', [220 140 320 180]);
add_line(mdl, 'headToDouble/1', 'leadCal/1', 'autorouting', 'on');
add_line(mdl, 'headToDouble/1', 'trimCal/1', 'autorouting', 'on');

% ---- quantisers: code = floor(16*x + 1/2), saturated, value = code/16 ----
% lead: W=8, I=4 -> codes -128..127 -> [-8, 7.9375]
% trim: W=7, I=3 -> codes -64..63   -> [-4, 3.9375]
quant(mdl, 'leadQ', 'leadCal', -8, 7.9375, 340, 40);
quant(mdl, 'trimQ', 'trimCal', -4, 3.9375, 340, 140);

% ---- root outports -------------------------------------------------------
addOut(mdl, 'lead', 1, 'fixdt(1,18,10)', 'leadQCast', 520, 40);
addOut(mdl, 'trim', 2, 'fixdt(1,18,10)', 'trimQCast', 520, 140);

% ---- payload widths (reported as values of fixdt(0,7,1)) ----------------
addBlk('simulink/Sources/Constant', [mdl '/leadBitsVal'], [340 240 380 260]);
set_param([mdl '/leadBitsVal'], 'Value', '8', 'OutDataTypeStr', 'fixdt(0,7,1)', ...
    'SampleTime', num2str(T));
addOut(mdl, 'leadBits', 3, 'fixdt(0,7,1)', 'leadBitsVal', 520, 240);
addBlk('simulink/Sources/Constant', [mdl '/trimBitsVal'], [340 300 380 320]);
set_param([mdl '/trimBitsVal'], 'Value', '7', 'OutDataTypeStr', 'fixdt(0,7,1)', ...
    'SampleTime', num2str(T));
addOut(mdl, 'trimBits', 4, 'fixdt(0,7,1)', 'trimBitsVal', 520, 300);
end

function p = P(x, y)
p = [x y x+30 y+20];
end

function addBlk(src, dst, pos)
add_block(src, dst, 'Position', pos);
end

function addLut(name, bp, tbl, pos)
addBlk('simulink/Lookup Tables/1-D Lookup Table', name, pos);
set_param(name, 'NumberOfTableDimensions', '1', ...
    'BreakpointsForDimension1', bp, 'Table', tbl, ...
    'InterpMethod', 'Linear point-slope', 'ExtrapMethod', 'Clip', ...
    'TableDataTypeStr', 'double', 'OutDataTypeStr', 'double', ...
    'IntermediateResultsDataTypeStr', 'double', 'InputSameDT', 'off');
end

function quant(mdl, pre, src, lo, hi, x, y)
base = [mdl '/' pre];
g1 = [base 'Scale'];   % *16
b1 = [base 'Half'];    % +1/2
fl = [base 'Floor'];   % floor
g2 = [base 'Unscale']; % /16
sa = [base 'Sat'];
cv = [base 'Cast'];
addBlk('simulink/Math Operations/Gain', g1, P(x,y));
set_param(g1, 'Gain', '16');
addBlk('simulink/Math Operations/Bias', b1, P(x+60,y));
set_param(b1, 'Bias', '0.5');
addBlk('simulink/Math Operations/Rounding Function', fl, P(x+120,y));
set_param(fl, 'Operator', 'floor');
addBlk('simulink/Math Operations/Gain', g2, P(x+180,y));
set_param(g2, 'Gain', '1/16');
addBlk('simulink/Discontinuities/Saturation', sa, P(x+240,y));
set_param(sa, 'UpperLimit', sprintf('%.17g', hi), 'LowerLimit', sprintf('%.17g', lo));
addBlk('simulink/Signal Attributes/Data Type Conversion', cv, P(x+300,y));
set_param(cv, 'OutDataTypeStr', 'fixdt(1,18,10)');
add_line(mdl, [src '/1'], [pre 'Scale/1'], 'autorouting', 'on');
add_line(mdl, [pre 'Scale/1'], [pre 'Half/1'], 'autorouting', 'on');
add_line(mdl, [pre 'Half/1'], [pre 'Floor/1'], 'autorouting', 'on');
add_line(mdl, [pre 'Floor/1'], [pre 'Unscale/1'], 'autorouting', 'on');
add_line(mdl, [pre 'Unscale/1'], [pre 'Sat/1'], 'autorouting', 'on');
add_line(mdl, [pre 'Sat/1'], [pre 'Cast/1'], 'autorouting', 'on');
end

function addOut(mdl, name, port, dt, src, x, y)
blk = [mdl '/' name];
add_block('simulink/Sinks/Out1', blk, 'Position', [x y x+30 y+14]);
set_param(blk, 'Port', num2str(port), 'OutDataTypeStr', dt, 'SampleTime', '0.25');
add_line(mdl, [src '/1'], [name '/1'], 'autorouting', 'on');
end
