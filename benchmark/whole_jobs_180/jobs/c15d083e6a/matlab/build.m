function mdl = build()
%BUILD  Construct the wash-manifold head regulator and return its model name.
%
%   Inports : Demand, Sense      fixdt(0,11,6), 0.0625 s
%   Outports: Drive, Trim        Drive fixdt(0,10,5), Trim fixdt(1,11,6), 0.0625 s
%
%   Let e = Demand - Sense (kPa, exact), Tm = Trim word of previous tick (memory, starts 0):
%     Drive = floor_to_1/32( 9 + 0.75*e + Tm ), saturated to [0, 1023/32]
%     Trim  = floor_to_1/64( 7/8*Tm + 0.25*e ), saturated to [-1024/64, 1023/64]
%   Every intermediate is a dyadic rational of modest size, so double precision is exact;
%   the only rounding is the explicit Floor quantisation, followed by saturation.

mdl = 'wash_head_regulator';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StartTime', '0', 'SaveOutput', 'on', ...
    'SaveFormat', 'Dataset', 'ReturnWorkspaceOutputs', 'on');

TS = '0.0625';
DT_IN  = 'fixdt(0,11,6)';
DT_DRV = 'fixdt(0,10,5)';
DT_TRM = 'fixdt(1,11,6)';

% ---- root ports ------------------------------------------------------------
p = [mdl '/'];
inD = add_block('simulink/Sources/In1', [p 'Demand'], 'Position', [30 40 60 54]);
set_param(inD, 'OutDataTypeStr', DT_IN, 'PortDimensions', '1', 'SampleTime', TS);
inS = add_block('simulink/Sources/In1', [p 'Sense'], 'Position', [30 110 60 124]);
set_param(inS, 'OutDataTypeStr', DT_IN, 'PortDimensions', '1', 'SampleTime', TS);
outDrv = add_block('simulink/Sinks/Out1', [p 'Drive'], 'Position', [900 40 930 54]);
set_param(outDrv, 'OutDataTypeStr', DT_DRV, 'PortDimensions', '1', 'SampleTime', TS);
outTrm = add_block('simulink/Sinks/Out1', [p 'Trim'], 'Position', [900 300 930 314]);
set_param(outTrm, 'OutDataTypeStr', DT_TRM, 'PortDimensions', '1', 'SampleTime', TS);

% ---- inputs in double -----------------------------------------------------
dD = addB('simulink/Signal Attributes/Data Type Conversion', [p 'Demand_dbl'], [100 35 150 60]);
set_param(dD, 'OutDataTypeStr', 'double');
dS = addB('simulink/Signal Attributes/Data Type Conversion', [p 'Sense_dbl'], [100 105 150 130]);
set_param(dS, 'OutDataTypeStr', 'double');

eSum = addB('simulink/Math Operations/Sum', [p 'Error'], [200 60 230 110]);
set_param(eSum, 'Inputs', '+-', 'IconShape', 'round');

% ---- memory ---------------------------------------------------------------
ud = addB('simulink/Discrete/Unit Delay', [p 'Trim_Memory'], [600 300 640 330]);
set_param(ud, 'InitialCondition', '0', 'SampleTime', TS);
udD = addB('simulink/Signal Attributes/Data Type Conversion', [p 'Memory_dbl'], [680 305 730 330]);
set_param(udD, 'OutDataTypeStr', 'double');

% ---- drive path -------------------------------------------------------------
gE75 = addB('simulink/Math Operations/Gain', [p 'Gain_0p75'], [300 60 340 90]);
set_param(gE75, 'Gain', '0.75');
c9 = addB('simulink/Sources/Constant', [p 'Bias_9V'], [300 140 330 160]);
set_param(c9, 'Value', '9', 'OutDataTypeStr', 'double', 'SampleTime', TS);
drvSum = addB('simulink/Math Operations/Sum', [p 'Drive_Sum'], [420 60 450 150]);
set_param(drvSum, 'Inputs', '+++', 'IconShape', 'round');
drvClip = addB('simulink/Discontinuities/Saturation', [p 'Drive_Clip'], [470 95 490 115]);
set_param(drvClip, 'UpperLimit', '1023/32', 'LowerLimit', '0');
drvQ = addB('simulink/Signal Attributes/Data Type Conversion', [p 'Drive_Quant'], [500 90 560 120]);
set_param(drvQ, 'OutDataTypeStr', DT_DRV, 'RndMeth', 'Floor', 'DoSatur', 'on');  % clip above already in range

% ---- trim path --------------------------------------------------------------
gM875 = addB('simulink/Math Operations/Gain', [p 'Gain_0p875'], [300 320 340 350]);
set_param(gM875, 'Gain', '0.875');
gE25 = addB('simulink/Math Operations/Gain', [p 'Gain_0p25'], [300 380 340 410]);
set_param(gE25, 'Gain', '0.25');
trmSum = addB('simulink/Math Operations/Sum', [p 'Trim_Sum'], [420 330 450 400]);
set_param(trmSum, 'Inputs', '++', 'IconShape', 'round');
trmClip = addB('simulink/Discontinuities/Saturation', [p 'Trim_Clip'], [470 350 490 370]);
set_param(trmClip, 'UpperLimit', '1023/64', 'LowerLimit', '-1024/64');
trmQ = addB('simulink/Signal Attributes/Data Type Conversion', [p 'Trim_Quant'], [500 345 560 375]);
set_param(trmQ, 'OutDataTypeStr', DT_TRM, 'RndMeth', 'Floor', 'DoSatur', 'on');

% ---- wiring -----------------------------------------------------------------
add_line(mdl, 'Demand/1', 'Demand_dbl/1');
add_line(mdl, 'Sense/1', 'Sense_dbl/1');
add_line(mdl, 'Demand_dbl/1', 'Error/1');
add_line(mdl, 'Sense_dbl/1', 'Error/2');

add_line(mdl, 'Error/1', 'Gain_0p75/1');
add_line(mdl, 'Error/1', 'Gain_0p25/1');
add_line(mdl, 'Gain_0p75/1', 'Drive_Sum/1');
add_line(mdl, 'Bias_9V/1', 'Drive_Sum/2');
add_line(mdl, 'Memory_dbl/1', 'Drive_Sum/3');
add_line(mdl, 'Drive_Sum/1', 'Drive_Clip/1');
add_line(mdl, 'Drive_Clip/1', 'Drive_Quant/1');
add_line(mdl, 'Drive_Quant/1', 'Drive/1');

add_line(mdl, 'Trim_Memory/1', 'Memory_dbl/1');
add_line(mdl, 'Memory_dbl/1', 'Gain_0p875/1');
add_line(mdl, 'Gain_0p875/1', 'Trim_Sum/1');
add_line(mdl, 'Gain_0p25/1', 'Trim_Sum/2');
add_line(mdl, 'Trim_Sum/1', 'Trim_Clip/1');
add_line(mdl, 'Trim_Clip/1', 'Trim_Quant/1');
add_line(mdl, 'Trim_Quant/1', 'Trim/1');
add_line(mdl, 'Trim_Quant/1', 'Trim_Memory/1');
end

function h = addB(src, dst, pos)
    h = add_block(src, dst, 'Position', pos);
end
