function mdl = build()
%BUILD  Track curvature at stamped marks: builds the Simulink model in memory.
%   mdl = build() returns the name of the loaded model. No test stimulus,
%   no external files, no code generation.
%
%   Arithmetic (all exact):
%     height words h (fixdt(1,13,5), 1/32 mm); a,b,c = last three accepted h.
%     W = c - 2b + a  in words of 1/32 mm, exact in fixdt(1,16,5).
%     bend word = floor(W/2) (= floor to 1/16 mm), saturated to [-512,511]
%     (fixdt(1,10,4)).
%     n = strip mark count in uint8: seam clears it, each mark adds 1, max 3.
%     ready = (n >= 3); bend = ready ? bend word : 0.
%   Shift register on mark: a<-b, b<-c, c<-h. Idle ticks change nothing,
%   so both outputs hold. Stale a,b,c after a seam are never reported,
%   because ready needs three marks after that seam.

mdl = 'track_curvature_marks';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625');

T   = '0.0625';
HT  = 'fixdt(1,13,5)';   % height and the stored heights a, b, c
WT  = 'fixdt(1,16,5)';   % exact curvature sum W (1/32 mm units)
BT  = 'fixdt(1,10,4)';   % bend port
FT  = 'fixdt(0,3,0)';    % flags
UT  = 'uint8';           % strip mark count

% ---- root inports and outports -------------------------------------------
blk(mdl, 'simulink/Sources/In1', 'height', 'Port', '1', 'OutDataTypeStr', HT, ...
    'SampleTime', T, 'PortDimensions', '1');
blk(mdl, 'simulink/Sources/In1', 'mark', 'Port', '2', 'OutDataTypeStr', FT, ...
    'SampleTime', T, 'PortDimensions', '1');
blk(mdl, 'simulink/Sources/In1', 'seam', 'Port', '3', 'OutDataTypeStr', FT, ...
    'SampleTime', T, 'PortDimensions', '1');
blk(mdl, 'simulink/Sinks/Out1', 'ready', 'Port', '1', 'PortDimensions', '1');
blk(mdl, 'simulink/Sinks/Out1', 'bend', 'Port', '2', 'PortDimensions', '1');

% ---- strip mark count: n = min(3, (seam ? 0 : n_prev) + mark) -------------
blk(mdl, 'simulink/Sources/Constant', 'zero_u8', 'Value', '0', 'OutDataTypeStr', UT);
blk(mdl, 'simulink/Sources/Constant', 'three_u8_a', 'Value', '3', 'OutDataTypeStr', UT);
blk(mdl, 'simulink/Sources/Constant', 'three_u8_b', 'Value', '3', 'OutDataTypeStr', UT);
blk(mdl, 'simulink/Discrete/Unit Delay', 'n_prev', 'InitialCondition', '0');
blk(mdl, 'simulink/Signal Routing/Switch', 'n_base', 'Criteria', 'u2 ~= 0', ...
    'Threshold', '0', 'OutDataTypeStr', UT);
blk(mdl, 'simulink/Math Operations/Sum', 'n_sum', 'Inputs', '++', ...
    'OutDataTypeStr', UT, 'AccumDataTypeStr', UT, 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Math Operations/MinMax', 'n_min', 'Function', 'min', ...
    'Inputs', '2', 'OutDataTypeStr', UT);
blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'n_st', ...
    'OutDataTypeStr', UT, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Logic and Bit Operations/Relational Operator', 'n_ge3', ...
    'Operator', '>=', 'OutDataTypeStr', 'boolean');
blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ready_cv', ...
    'OutDataTypeStr', FT, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');

ln(mdl, 'seam', 1, 'n_base', 2);
ln(mdl, 'n_prev', 1, 'n_base', 3);
ln(mdl, 'zero_u8', 1, 'n_base', 1);
ln(mdl, 'n_base', 1, 'n_sum', 1);
ln(mdl, 'mark', 1, 'n_sum', 2);
ln(mdl, 'n_sum', 1, 'n_min', 1);
ln(mdl, 'three_u8_a', 1, 'n_min', 2);
ln(mdl, 'n_min', 1, 'n_st', 1);
ln(mdl, 'n_st', 1, 'n_prev', 1);
ln(mdl, 'n_st', 1, 'n_ge3', 1);
ln(mdl, 'three_u8_b', 1, 'n_ge3', 2);
ln(mdl, 'n_ge3', 1, 'ready_cv', 1);
ln(mdl, 'ready_cv', 1, 'ready', 1);

% ---- last three accepted heights: a (oldest), b, c (newest) --------------
blk(mdl, 'simulink/Discrete/Unit Delay', 'a_prev', 'InitialCondition', '0');
blk(mdl, 'simulink/Discrete/Unit Delay', 'b_prev', 'InitialCondition', '0');
blk(mdl, 'simulink/Discrete/Unit Delay', 'c_prev', 'InitialCondition', '0');
blk(mdl, 'simulink/Signal Routing/Switch', 'a_nx', 'Criteria', 'u2 ~= 0', ...
    'Threshold', '0', 'OutDataTypeStr', HT);
blk(mdl, 'simulink/Signal Routing/Switch', 'b_nx', 'Criteria', 'u2 ~= 0', ...
    'Threshold', '0', 'OutDataTypeStr', HT);
blk(mdl, 'simulink/Signal Routing/Switch', 'c_nx', 'Criteria', 'u2 ~= 0', ...
    'Threshold', '0', 'OutDataTypeStr', HT);
blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'a_st', ...
    'OutDataTypeStr', HT, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'b_st', ...
    'OutDataTypeStr', HT, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'c_st', ...
    'OutDataTypeStr', HT, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');

% a' = mark ? b : a ; b' = mark ? c : b ; c' = mark ? h : c
ln(mdl, 'b_prev', 1, 'a_nx', 1);
ln(mdl, 'mark', 1, 'a_nx', 2);
ln(mdl, 'a_prev', 1, 'a_nx', 3);
ln(mdl, 'c_prev', 1, 'b_nx', 1);
ln(mdl, 'mark', 1, 'b_nx', 2);
ln(mdl, 'b_prev', 1, 'b_nx', 3);
ln(mdl, 'height', 1, 'c_nx', 1);
ln(mdl, 'mark', 1, 'c_nx', 2);
ln(mdl, 'c_prev', 1, 'c_nx', 3);
ln(mdl, 'a_nx', 1, 'a_st', 1);
ln(mdl, 'b_nx', 1, 'b_st', 1);
ln(mdl, 'c_nx', 1, 'c_st', 1);
ln(mdl, 'a_st', 1, 'a_prev', 1);
ln(mdl, 'b_st', 1, 'b_prev', 1);
ln(mdl, 'c_st', 1, 'c_prev', 1);

% ---- curvature: W = c - 2b + a (exact), bend = floor(W/2), saturated -----
blk(mdl, 'simulink/Math Operations/Gain', 'minus_two_b', 'Gain', '-2', ...
    'ParamDataTypeStr', 'fixdt(1,2,0)', 'OutDataTypeStr', WT, ...
    'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Math Operations/Sum', 'W', 'Inputs', '+++', ...
    'OutDataTypeStr', WT, 'AccumDataTypeStr', WT, 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'bend_cv', ...
    'OutDataTypeStr', BT, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');
blk(mdl, 'simulink/Sources/Constant', 'zero_bend', 'Value', '0', 'OutDataTypeStr', BT);
blk(mdl, 'simulink/Signal Routing/Switch', 'bend_sel', 'Criteria', 'u2 ~= 0', ...
    'Threshold', '0', 'OutDataTypeStr', BT);

ln(mdl, 'b_st', 1, 'minus_two_b', 1);
ln(mdl, 'c_st', 1, 'W', 1);
ln(mdl, 'minus_two_b', 1, 'W', 2);
ln(mdl, 'a_st', 1, 'W', 3);
ln(mdl, 'W', 1, 'bend_cv', 1);
ln(mdl, 'bend_cv', 1, 'bend_sel', 1);
ln(mdl, 'n_ge3', 1, 'bend_sel', 2);
ln(mdl, 'zero_bend', 1, 'bend_sel', 3);
ln(mdl, 'bend_sel', 1, 'bend', 1);
end

function blk(mdl, lib, name, varargin)
%BLK  Add a library block with its parameters, named name, in mdl.
p = [mdl '/' name];
add_block(lib, p);
for k = 1:2:numel(varargin)
    set_param(p, varargin{k}, varargin{k+1});
end
end

function ln(mdl, src, sport, dst, dport)
%LN  Connect output sport of block src to input dport of block dst.
add_line(mdl, [src '/' num2str(sport)], [dst '/' num2str(dport)], ...
    'autorouting', 'off');
end
