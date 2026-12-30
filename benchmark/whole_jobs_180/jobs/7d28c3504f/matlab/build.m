function mdl = build()
% Transient recorder lane priority: forwards the two strongest of three
% probe readings (signed, unscaled) and their probe numbers.
%   Peaks  : fixdt(1,10,6), dim 2, rank-1 and rank-2 readings
%   Origin : fixdt(0,4,1), dim 2, decoded probe numbers (stored word = 2*probe)
% Stateless, combinational, no latency.
%
% Ranking key per probe i (stored word q_i, i = 1..3):
%   key_i = 4*|q_i| - i
% Keys are pairwise distinct and their descending order is exactly the
% required order (magnitude descending, ties to smaller probe number).
% Rank 1 = max key; rank 2 = median of the three keys.
% Probe index recovered from a key k as mod(-k, 4).

T = 0.0078125;
mdl = 'lane_priority_recorder';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(T, '%.10g'));
set_param(mdl, 'SaveFormat', 'Dataset', 'SaveOutput', 'on');

% ---- root Inport / Outports
pin = add_blk(mdl, 'simulink/Sources/In1', 'Probes', [30 60 60 74]);
set_param(pin, 'OutDataTypeStr', 'fixdt(1,10,6)', 'PortDimensions', '3', ...
    'SampleTime', num2str(T, '%.10g'));

pout1 = add_blk(mdl, 'simulink/Sinks/Out1', 'Peaks', [1000 60 1030 74]);
set_param(pout1, 'OutDataTypeStr', 'fixdt(1,10,6)', 'PortDimensions', '2', ...
    'SampleTime', num2str(T, '%.10g'));
pout2 = add_blk(mdl, 'simulink/Sinks/Out1', 'Origin', [1000 200 1030 214]);
set_param(pout2, 'OutDataTypeStr', 'fixdt(0,4,1)', 'PortDimensions', '2', ...
    'SampleTime', num2str(T, '%.10g'));

% ---- readings to stored-word integers
dtc_in = add_blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ToDouble', [90 60 130 74]);
set_param(dtc_in, 'OutDataTypeStr', 'double');
gain_q = add_blk(mdl, 'simulink/Math Operations/Gain', 'ToStoredWord', [150 60 190 74]);
set_param(gain_q, 'Gain', '64');
dmx_v = add_blk(mdl, 'simulink/Signal Routing/Demux', 'SplitV', [150 110 155 150]);
set_param(dmx_v, 'Outputs', '3');

% ---- keys: 4*|q| - i
abs_q = add_blk(mdl, 'simulink/Math Operations/Abs', 'AbsQ', [240 60 270 74]);
gain_k = add_blk(mdl, 'simulink/Math Operations/Gain', 'Times4', [290 60 330 74]);
set_param(gain_k, 'Gain', '4');
c_idx = add_blk(mdl, 'simulink/Sources/Constant', 'MinusIndex', [290 110 330 130]);
set_param(c_idx, 'Value', '[-1;-2;-3]');
add_k = add_blk(mdl, 'simulink/Math Operations/Add', 'Keys', [350 70 370 110]);
set_param(add_k, 'Inputs', '++');
dmx_k = add_blk(mdl, 'simulink/Signal Routing/Demux', 'SplitKeys', [390 70 395 130]);
set_param(dmx_k, 'Outputs', '3');

% ---- rank 1 key = max; rank 2 key = median of three keys
top_k = add_blk(mdl, 'simulink/Math Operations/MinMax', 'MaxKey', [420 60 450 90]);
set_param(top_k, 'Function', 'max', 'Inputs', '3');
mn12 = add_blk(mdl, 'simulink/Math Operations/MinMax', 'Min12', [420 110 450 130]);
set_param(mn12, 'Function', 'min', 'Inputs', '2');
mx12 = add_blk(mdl, 'simulink/Math Operations/MinMax', 'Max12', [420 150 450 170]);
set_param(mx12, 'Function', 'max', 'Inputs', '2');
mnx = add_blk(mdl, 'simulink/Math Operations/MinMax', 'MinMax12_3', [470 150 500 170]);
set_param(mnx, 'Function', 'min', 'Inputs', '2');
med_k = add_blk(mdl, 'simulink/Math Operations/MinMax', 'MedianKey', [520 120 550 150]);
set_param(med_k, 'Function', 'max', 'Inputs', '2');

% ---- index recovery: mod(-key, 4)
neg1 = add_blk(mdl, 'simulink/Math Operations/Gain', 'NegTop', [470 60 500 90]);
set_param(neg1, 'Gain', '-1');
neg2 = add_blk(mdl, 'simulink/Math Operations/Gain', 'NegMed', [570 120 600 150]);
set_param(neg2, 'Gain', '-1');
c4a = add_blk(mdl, 'simulink/Sources/Constant', 'Four_a', [500 40 520 52]);
set_param(c4a, 'Value', '4');
c4b = add_blk(mdl, 'simulink/Sources/Constant', 'Four_b', [620 120 640 132]);
set_param(c4b, 'Value', '4');
mod1 = add_blk(mdl, 'simulink/Math Operations/Math Function', 'IdxRank1', [530 60 560 90]);
set_param(mod1, 'Operator', 'mod');
mod2 = add_blk(mdl, 'simulink/Math Operations/Math Function', 'IdxRank2', [650 120 680 150]);
set_param(mod2, 'Operator', 'mod');

% ---- select signed readings
sel1 = add_blk(mdl, 'simulink/Signal Routing/Multiport Switch', 'SelectRank1', [600 170 630 230]);
set_param(sel1, 'Inputs', '3', 'DataPortOrder', 'One-based contiguous');
sel2 = add_blk(mdl, 'simulink/Signal Routing/Multiport Switch', 'SelectRank2', [700 170 730 230]);
set_param(sel2, 'Inputs', '3', 'DataPortOrder', 'One-based contiguous');

% ---- outputs
mux_p = add_blk(mdl, 'simulink/Signal Routing/Mux', 'PeakMux', [760 170 765 230]);
set_param(mux_p, 'Inputs', '2');
dtc_p = add_blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ToPeaks', [790 180 830 220]);
set_param(dtc_p, 'OutDataTypeStr', 'fixdt(1,10,6)');
mux_o = add_blk(mdl, 'simulink/Signal Routing/Mux', 'OriginMux', [760 260 765 300]);
set_param(mux_o, 'Inputs', '2');
dtc_o = add_blk(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ToOrigin', [790 260 830 300]);
set_param(dtc_o, 'OutDataTypeStr', 'fixdt(0,4,1)');

% ---- wiring
L = @(s, d) add_line(mdl, s, d, 'autorouting', 'on');
L('Probes/1', 'ToDouble/1');
L('ToDouble/1', 'ToStoredWord/1');
L('ToDouble/1', 'SplitV/1');
L('ToStoredWord/1', 'AbsQ/1');
L('AbsQ/1', 'Times4/1');
L('Times4/1', 'Keys/1');
L('MinusIndex/1', 'Keys/2');
L('Keys/1', 'SplitKeys/1');
L('SplitKeys/1', 'MaxKey/1');
L('SplitKeys/2', 'MaxKey/2');
L('SplitKeys/3', 'MaxKey/3');
L('SplitKeys/1', 'Min12/1');
L('SplitKeys/2', 'Min12/2');
L('SplitKeys/1', 'Max12/1');
L('SplitKeys/2', 'Max12/2');
L('Max12/1', 'MinMax12_3/1');
L('SplitKeys/3', 'MinMax12_3/2');
L('Min12/1', 'MedianKey/1');
L('MinMax12_3/1', 'MedianKey/2');
L('MaxKey/1', 'NegTop/1');
L('MedianKey/1', 'NegMed/1');
L('NegTop/1', 'IdxRank1/1');
L('Four_a/1', 'IdxRank1/2');
L('NegMed/1', 'IdxRank2/1');
L('Four_b/1', 'IdxRank2/2');
L('IdxRank1/1', 'SelectRank1/1');
L('IdxRank2/1', 'SelectRank2/1');
L('SplitV/1', 'SelectRank1/2');
L('SplitV/2', 'SelectRank1/3');
L('SplitV/3', 'SelectRank1/4');
L('SplitV/1', 'SelectRank2/2');
L('SplitV/2', 'SelectRank2/3');
L('SplitV/3', 'SelectRank2/4');
L('SelectRank1/1', 'PeakMux/1');
L('SelectRank2/1', 'PeakMux/2');
L('PeakMux/1', 'ToPeaks/1');
L('ToPeaks/1', 'Peaks/1');
L('IdxRank1/1', 'OriginMux/1');
L('IdxRank2/1', 'OriginMux/2');
L('OriginMux/1', 'ToOrigin/1');
L('ToOrigin/1', 'Origin/1');

% name the signals so logged Dataset elements carry the port names
set_param(get_param(get_param([mdl '/Peaks'], 'PortHandles').Inport(1), 'Line'), 'Name', 'Peaks');
set_param(get_param(get_param([mdl '/Origin'], 'PortHandles').Inport(1), 'Line'), 'Name', 'Origin');
set_param(get_param(get_param([mdl '/Probes'], 'PortHandles').Outport(1), 'Line'), 'Name', 'Probes');

end

function b = add_blk(mdl, src, name, pos)
b = [mdl '/' name];
add_block(src, b, 'Position', pos);
end
