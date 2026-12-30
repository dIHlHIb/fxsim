function mdl = build()
%BUILD  Construct the press-bed vibration separation model (no arguments).
%   Returns the name of the loaded Simulink model.
%
%   Per lane (front, center, rear), with raw readings x(t), x(t-1), x(t-2)
%   and zeros before tick 0:
%     Bed  = (3*x(t-2) + 2*x(t-1) + 3*x(t))/8   [mm/s]  -> q = round(32*Bed),  k = 9
%     Lift = (x(t) - x(t-2))/2                  [mm/s]  -> q = round(16*Lift), k = 8
%   Payload stored integers are carried on fixdt(1,13,0) containers.
%   Width reports: BedBits = 9, LiftBits = 8 (fixdt(0,4,0)).
%   Packet cost = 3*9 + 3*8 + 2 = 53 bits per tick (<= 56).
%   Error bounds: Bed rounding step 2^-5, so |err| <= 2^-6 = 1/64;
%                 Lift rounding step 2^-4, so |err| <= 2^-5 = 1/32.

T   = 0.00390625;            % fixed step = port period (2^-8 s)
mdl = 'press_vib';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(T, '%.17g'), 'StopTime', '10');

ts = num2str(T, '%.17g');
px = @(c, r) [30 + 130*c, 30 + 55*r, 110 + 130*c, 70 + 55*r];

% ---- root input ------------------------------------------------------------
addb(mdl, 'simulink/Sources/In1', 'Motion', px(0,0), ...
    {'OutDataTypeStr','fixdt(1,10,7)','PortDimensions','[3]','SampleTime',ts});
addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'ToDouble', px(1,0), ...
    {'OutDataTypeStr','double'});
add_line(mdl, 'Motion/1', 'ToDouble/1');

% ---- raw history: x(t-1), x(t-2), zeros before tick 0 -----------------------
addb(mdl, 'simulink/Discrete/Unit Delay', 'Z1', px(2,0), ...
    {'InitialCondition','0','SampleTime',ts});
addb(mdl, 'simulink/Discrete/Unit Delay', 'Z2', px(3,0), ...
    {'InitialCondition','0','SampleTime',ts});
add_line(mdl, 'ToDouble/1', 'Z1/1');
add_line(mdl, 'Z1/1', 'Z2/1');

% ---- Bed branch: 12*a + 8*b + 12*c  (= 32*Bed) -----------------------------
addb(mdl, 'simulink/Math Operations/Gain', 'GBa', px(0,1), {'Gain','12'});
addb(mdl, 'simulink/Math Operations/Gain', 'GBb', px(1,1), {'Gain','8'});
addb(mdl, 'simulink/Math Operations/Gain', 'GBc', px(2,1), {'Gain','12'});
addb(mdl, 'simulink/Math Operations/Sum', 'SumBed', px(3,1), {'Inputs','+++'});
add_line(mdl, 'Z2/1', 'GBa/1');
add_line(mdl, 'Z1/1', 'GBb/1');
add_line(mdl, 'ToDouble/1', 'GBc/1');
add_line(mdl, 'GBa/1', 'SumBed/1');
add_line(mdl, 'GBb/1', 'SumBed/2');
add_line(mdl, 'GBc/1', 'SumBed/3');

% ---- Lift branch: 8*c - 8*a  (= 16*Lift) -----------------------------------
addb(mdl, 'simulink/Math Operations/Gain', 'GLc', px(0,2), {'Gain','8'});
addb(mdl, 'simulink/Math Operations/Gain', 'GLa', px(1,2), {'Gain','-8'});
addb(mdl, 'simulink/Math Operations/Sum', 'SumLift', px(2,2), {'Inputs','++'});
add_line(mdl, 'ToDouble/1', 'GLc/1');
add_line(mdl, 'Z2/1', 'GLa/1');
add_line(mdl, 'GLc/1', 'SumLift/1');
add_line(mdl, 'GLa/1', 'SumLift/2');

% ---- quantise to payload integers and carry on 13-bit containers -----------
addb(mdl, 'simulink/Math Operations/Rounding Function', 'RndBed', px(4,1), {'Operator','round'});
addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'CvtBed', px(5,1), ...
    {'OutDataTypeStr','fixdt(1,13,0)','RndMeth','Nearest','SaturateOnIntegerOverflow','on'});
add_line(mdl, 'SumBed/1', 'RndBed/1');
add_line(mdl, 'RndBed/1', 'CvtBed/1');

addb(mdl, 'simulink/Math Operations/Rounding Function', 'RndLift', px(3,2), {'Operator','round'});
addb(mdl, 'simulink/Signal Attributes/Data Type Conversion', 'CvtLift', px(4,2), ...
    {'OutDataTypeStr','fixdt(1,13,0)','RndMeth','Nearest','SaturateOnIntegerOverflow','on'});
add_line(mdl, 'SumLift/1', 'RndLift/1');
add_line(mdl, 'RndLift/1', 'CvtLift/1');

% ---- root outputs ----------------------------------------------------------
addb(mdl, 'simulink/Sinks/Out1', 'Bed', px(6,1), {'OutDataTypeStr','fixdt(1,13,0)'});
addb(mdl, 'simulink/Sinks/Out1', 'Lift', px(6,2), {'OutDataTypeStr','fixdt(1,13,0)'});
add_line(mdl, 'CvtBed/1', 'Bed/1');
add_line(mdl, 'CvtLift/1', 'Lift/1');

% ---- width reports (configuration readback, constant every tick) -----------
addb(mdl, 'simulink/Sources/Constant', 'BedBitsVal', px(0,3), ...
    {'Value','9','OutDataTypeStr','fixdt(0,4,0)','SampleTime',ts});
addb(mdl, 'simulink/Sources/Constant', 'LiftBitsVal', px(1,3), ...
    {'Value','8','OutDataTypeStr','fixdt(0,4,0)','SampleTime',ts});
addb(mdl, 'simulink/Sinks/Out1', 'BedBits', px(6,3), {'OutDataTypeStr','fixdt(0,4,0)'});
addb(mdl, 'simulink/Sinks/Out1', 'LiftBits', px(6,4), {'OutDataTypeStr','fixdt(0,4,0)'});
add_line(mdl, 'BedBitsVal/1', 'BedBits/1');
add_line(mdl, 'LiftBitsVal/1', 'LiftBits/1');

% ---- root port order: Inports Motion; Outports Bed, Lift, BedBits, LiftBits -
set_param([mdl '/Bed'],      'Port', '1');
set_param([mdl '/Lift'],     'Port', '2');
set_param([mdl '/BedBits'],  'Port', '3');
set_param([mdl '/LiftBits'], 'Port', '4');

end

function addb(mdl, src, name, pos, kv)
blk = [mdl '/' name];
add_block(src, blk, 'Position', pos, 'MakeNameUnique', 'off');
for i = 1:2:numel(kv)
    set_param(blk, kv{i}, kv{i+1});
end
end
